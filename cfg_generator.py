import argparse
import sys
import re
from pycparser import c_parser, c_ast, c_generator
import graphviz
import os

# Add common Windows Graphviz installation paths to PATH so it works out of the box
common_paths = [
    r"C:\Program Files\Graphviz\bin",
    r"C:\Program Files (x86)\Graphviz\bin"
]
for p in common_paths:
    if os.path.exists(p) and p not in os.environ.get("PATH", ""):
        os.environ["PATH"] += os.pathsep + p


class CFGBuilder:
    def __init__(self):
        self.nodes = {}
        self.edges = []
        self.node_counter = 0
        self.generator = c_generator.CGenerator()
        self.end_node_id = None

    def new_node(self, label, shape="box"):
        self.node_counter += 1
        node_id = f"n{self.node_counter}"
        self.nodes[node_id] = {"label": label, "shape": shape}
        return node_id

    def add_edge(self, src, dst, label=""):
        if src and dst:
            self.edges.append((src, dst, label))

    def get_text(self, node):
        if node is None:
            return ""
        if isinstance(node, str):
            return node
        try:
            return self.generator.visit(node)
        except Exception:
            return str(type(node).__name__)

    def is_simple_stmt(self, stmt):
        if stmt is None:
            return False
        ctrl_flow = (c_ast.If, c_ast.For, c_ast.While, c_ast.DoWhile, c_ast.Switch, 
                     c_ast.Break, c_ast.Continue, c_ast.Return, c_ast.Case, c_ast.Default, 
                     c_ast.Compound, getattr(c_ast, "Label", None), getattr(c_ast, "Goto", None), c_ast.EmptyStatement)
        # Filter None from ctrl_flow (in case pycparser version differs)
        ctrl_flow = tuple(c for c in ctrl_flow if c is not None)
        return not isinstance(stmt, ctrl_flow)

    def build_block(self, items, next_node_id, loop_ctx):
        if not items:
            return next_node_id
            
        groups = []
        current_group = []
        for item in items:
            if self.is_simple_stmt(item):
                current_group.append(item)
            else:
                if current_group:
                    groups.append(current_group)
                    current_group = []
                groups.append(item)
        if current_group:
            groups.append(current_group)
            
        curr_next = next_node_id
        for group in reversed(groups):
            if isinstance(group, list):
                texts = []
                for stmt in group:
                    text = self.get_text(stmt).strip()
                    if text:
                        texts.append(text)
                if texts:
                    label = "\\n".join(texts)
                    node_id = self.new_node(label, "box")
                    self.add_edge(node_id, curr_next)
                    curr_next = node_id
            else:
                curr_next = self.build_stmt(group, curr_next, loop_ctx)
                
        return curr_next

    def build_stmt(self, stmt, next_node_id, loop_ctx):
        if stmt is None:
            return next_node_id
            
        if isinstance(stmt, c_ast.Compound):
            return self.build_block(stmt.block_items, next_node_id, loop_ctx)
            
        elif isinstance(stmt, c_ast.If):
            cond_id = self.new_node(self.get_text(stmt.cond), "diamond")
            true_id = self.build_stmt(stmt.iftrue, next_node_id, loop_ctx) if stmt.iftrue else next_node_id
            false_id = self.build_stmt(stmt.iffalse, next_node_id, loop_ctx) if stmt.iffalse else next_node_id
            
            self.add_edge(cond_id, true_id, "True")
            self.add_edge(cond_id, false_id, "False")
            return cond_id

        elif isinstance(stmt, c_ast.While):
            cond_id = self.new_node(self.get_text(stmt.cond), "diamond")
            new_loop_ctx = dict(loop_ctx) if loop_ctx else {}
            new_loop_ctx["break"] = next_node_id
            new_loop_ctx["continue"] = cond_id
            
            body_id = self.build_stmt(stmt.stmt, cond_id, new_loop_ctx)
            self.add_edge(cond_id, body_id, "True")
            self.add_edge(cond_id, next_node_id, "False")
            return cond_id

        elif isinstance(stmt, c_ast.DoWhile):
            cond_id = self.new_node(self.get_text(stmt.cond), "diamond")
            new_loop_ctx = dict(loop_ctx) if loop_ctx else {}
            new_loop_ctx["break"] = next_node_id
            new_loop_ctx["continue"] = cond_id
            
            body_id = self.build_stmt(stmt.stmt, cond_id, new_loop_ctx)
            self.add_edge(cond_id, body_id, "True")
            self.add_edge(cond_id, next_node_id, "False")
            return body_id

        elif isinstance(stmt, c_ast.For):
            cond_text = self.get_text(stmt.cond) if stmt.cond else "True"
            cond_id = self.new_node(cond_text, "diamond")
            
            update_id = cond_id
            if stmt.next:
                update_id = self.new_node(self.get_text(stmt.next), "box")
                self.add_edge(update_id, cond_id)
                
            new_loop_ctx = dict(loop_ctx) if loop_ctx else {}
            new_loop_ctx["break"] = next_node_id
            new_loop_ctx["continue"] = update_id
            
            body_id = self.build_stmt(stmt.stmt, update_id, new_loop_ctx)
            self.add_edge(cond_id, body_id, "True")
            self.add_edge(cond_id, next_node_id, "False")
            
            entry_id = cond_id
            if stmt.init:
                init_id = self.build_stmt(stmt.init, cond_id, loop_ctx)
                entry_id = init_id
            return entry_id

        elif isinstance(stmt, c_ast.Break):
            if loop_ctx and "break" in loop_ctx:
                node_id = self.new_node("break", "box")
                self.add_edge(node_id, loop_ctx["break"])
                return node_id
            return next_node_id
            
        elif isinstance(stmt, c_ast.Continue):
            if loop_ctx and "continue" in loop_ctx:
                node_id = self.new_node("continue", "box")
                self.add_edge(node_id, loop_ctx["continue"])
                return node_id
            return next_node_id

        elif isinstance(stmt, c_ast.Return):
            expr_text = self.get_text(stmt.expr) if stmt.expr else ""
            node_id = self.new_node(f"return {expr_text}".strip(), "box")
            if self.end_node_id:
                self.add_edge(node_id, self.end_node_id)
            return node_id

        elif isinstance(stmt, c_ast.Switch):
            switch_id = self.new_node("switch(" + self.get_text(stmt.cond) + ")", "diamond")
            new_loop_ctx = dict(loop_ctx) if loop_ctx else {}
            new_loop_ctx["break"] = next_node_id
            body_id = self.build_stmt(stmt.stmt, next_node_id, new_loop_ctx)
            self.add_edge(switch_id, body_id)
            return switch_id
            
        elif isinstance(stmt, c_ast.Case):
            node_id = self.new_node("case " + self.get_text(stmt.expr) + ":", "box")
            if getattr(stmt, 'stmts', None):
                block_entry = self.build_block(stmt.stmts, next_node_id, loop_ctx)
                self.add_edge(node_id, block_entry)
            else:
                self.add_edge(node_id, next_node_id)
            return node_id

        elif isinstance(stmt, c_ast.Default):
            node_id = self.new_node("default:", "box")
            if getattr(stmt, 'stmts', None):
                block_entry = self.build_block(stmt.stmts, next_node_id, loop_ctx)
                self.add_edge(node_id, block_entry)
            else:
                self.add_edge(node_id, next_node_id)
            return node_id

        elif isinstance(stmt, c_ast.DeclList):
            node_id = self.new_node(self.get_text(stmt), "box")
            self.add_edge(node_id, next_node_id)
            return node_id
            
        elif isinstance(stmt, c_ast.EmptyStatement):
            return next_node_id

        else:
            text = self.get_text(stmt).strip()
            if not text:
                return next_node_id
            node_id = self.new_node(text, "box")
            self.add_edge(node_id, next_node_id)
            return node_id

def process_function(func_def):
    builder = CFGBuilder()
    func_name = func_def.decl.name
    
    start_id = builder.new_node(f"Start {func_name}", "oval")
    end_id = builder.new_node(f"End {func_name}", "oval")
    builder.end_node_id = end_id
    
    if func_def.body:
        entry_id = builder.build_stmt(func_def.body, end_id, {})
        builder.add_edge(start_id, entry_id)
    else:
        builder.add_edge(start_id, end_id)
        
    return builder.nodes, builder.edges, func_name

def render_cfg(nodes, edges, func_name):
    graph_attr = {
        'bgcolor': 'transparent',
        'splines': 'ortho',
        'dpi': '96',
        'nodesep': '0.8',
        'ranksep': '0.8',
        'forcelabels': 'true',
        'outputorder': 'edgesfirst'
    }
    node_attr = {
        'fontname': 'Helvetica-Bold',
        'fontsize': '10',
        'margin': '0.1,0.05',
        'style': 'filled',
        'fillcolor': 'white'
    }
    edge_attr = {
        'fontname': 'Helvetica-Bold',
        'fontsize': '9',
    }
    
    dot = graphviz.Digraph(
        name=func_name, 
        format="png",
        graph_attr=graph_attr,
        node_attr=node_attr,
        edge_attr=edge_attr
    )
    
    for nid, attrs in nodes.items():
        dot.node(nid, attrs["label"], shape=attrs["shape"])
        
    for src, dst, label in edges:
        kwargs = {}
        if label:
            kwargs["xlabel"] = f'<<TABLE BORDER="0" CELLBORDER="0" CELLPADDING="2" BGCOLOR="white"><TR><TD><b>{label}</b></TD></TR></TABLE>>'
            if label == "True":
                kwargs["tailport"] = "sw"
            elif label == "False":
                kwargs["tailport"] = "se"
                
        dot.edge(src, dst, **kwargs)
        
    dot.save(f"{func_name}.dot")
    try:
        dot.render(f"{func_name}", format="png", cleanup=True)
        print(f"Generated {func_name}.dot and {func_name}.png")
    except graphviz.backend.execute.ExecutableNotFound:
        print(f"Generated {func_name}.dot")
        print("Warning: Graphviz system executable not found. Could not generate .png image.")
        print("Please install Graphviz (e.g., 'winget install graphviz') and add it to your PATH.")

class FuncDefVisitor(c_ast.NodeVisitor):
    def __init__(self):
        self.functions = []
    def visit_FuncDef(self, node):
        self.functions.append(node)

def preprocess_c_file(filename):
    with open(filename, 'r') as f:
        text = f.read()
        
    text = re.sub(r'//.*', '', text)
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.DOTALL)
    
    lines = text.split('\n')
    cleaned = []
    for line in lines:
        if re.match(r'^\s*#', line):
            cleaned.append("") 
        else:
            cleaned.append(line)
    return "\n".join(cleaned)

def main():
    parser = argparse.ArgumentParser(description="Generate CFG from C code")
    parser.add_argument("filepath", help="Path to the .c file")
    args = parser.parse_args()

    try:
        text = preprocess_c_file(args.filepath)
        cparser = c_parser.CParser()
        ast = cparser.parse(text, filename=args.filepath)
    except Exception as e:
        print(f"Error parsing file: {e}")
        sys.exit(1)

    visitor = FuncDefVisitor()
    visitor.visit(ast)

    for func in visitor.functions:
        nodes, edges, func_name = process_function(func)
        render_cfg(nodes, edges, func_name)

if __name__ == "__main__":
    main()
