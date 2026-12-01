"""Small local teaching examples; generated code never gets shell/file/network access."""
import ast
import json
import math
import operator
import re
import sqlite3
import time


def dataset_rows(dataset):
    columns, rows = dataset.get("columns", []), dataset.get("rows", [])
    types = dataset.get("types") or ["text"] * len(columns)
    if len(types) != len(columns) or any(kind not in ("text", "number") for kind in types):
        raise ValueError("请为每列注明文本或数值类型。")
    if len(columns) > 20 or len(rows) > 100 or len(set(columns)) != len(columns):
        raise ValueError("示例数据最多 20 列、100 行，列名不能重复。")
    if any(not isinstance(c, str) or not re.fullmatch(r"[\w\u4e00-\u9fff]{1,40}", c) for c in columns):
        raise ValueError("示例列名须为字母、数字、中文或下划线。")
    converted = []
    for row in rows:
        if len(row) != len(columns):
            raise ValueError("示例数据列数不一致。")
        values = []
        for value, kind in zip(row, types):
            text = str(value)
            if len(text) > 1000:
                raise ValueError("示例单元格过长。")
            value = text
            if kind == "number":
                number = float(text)
                if not math.isfinite(number) or abs(number) > 1e12:
                    raise ValueError("示例数值超出教学计算范围。")
                value = int(number) if number.is_integer() else number
            values.append(value)
        converted.append(values)
    return columns, converted, types


def sql_example(code, dataset):
    columns, rows, types = dataset_rows(dataset)
    with sqlite3.connect(":memory:") as conn:
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1_000_000)
        if columns:
            conn.execute('CREATE TABLE data (' + ','.join('"'+c+'" '+("NUMERIC" if kind == "number" else "TEXT")
                                                          for c,kind in zip(columns,types)) + ')')
            conn.executemany('INSERT INTO data VALUES ('+','.join('?' for _ in columns)+')', rows)
        conn.commit()
        conn.execute("PRAGMA query_only=ON")
        deadline = time.monotonic() + 1
        conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
        def authorize(action, arg1, arg2, *_):
            if action not in allowed or (action == sqlite3.SQLITE_FUNCTION and str(arg2).lower() == "load_extension"):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        conn.set_authorizer(authorize)
        cursor = conn.execute(code)
        result = cursor.fetchmany(101)
        if len(result) > 100:
            raise ValueError("查询结果超过 100 行，请缩小教学示例。")
        return json.dumps({"columns": [col[0] for col in cursor.description], "rows": result}, ensure_ascii=False, indent=2)


def python_example(code):
    """Interpret a deliberately small Python subset, rather than eval/exec generated code."""
    tree = ast.parse(code)
    if len(list(ast.walk(tree))) > 500:
        raise ValueError("示例代码过长。")
    names, output = {}, []
    functions = {"sum": sum, "len": len, "min": min, "max": max, "round": round,
                 "abs": abs, "sorted": sorted}
    operations = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
                  ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod}
    def expression(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, int, float, bool)):
            value = node.value
        elif isinstance(node, (ast.List, ast.Tuple)):
            value = [expression(item) for item in node.elts]
        elif isinstance(node, ast.Name) and node.id in names:
            value = names[node.id]
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            number = expression(node.operand)
            if not isinstance(number, (int, float)):
                raise ValueError("正负号仅支持数字。")
            value = number if isinstance(node.op, ast.UAdd) else -number
        elif isinstance(node, ast.BinOp) and type(node.op) in operations:
            left, right = expression(node.left), expression(node.right)
            if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
                raise ValueError("算术示例仅支持数字。")
            value = operations[type(node.op)](left, right)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in functions and not node.keywords:
            value = functions[node.func.id](*[expression(arg) for arg in node.args])
        elif isinstance(node, ast.Subscript):
            sequence, index = expression(node.value), expression(node.slice)
            if not isinstance(sequence, (list, tuple, str)) or type(index) is not int:
                raise ValueError("下标示例须使用整数位置。")
            value = sequence[index]
        else:
            raise ValueError("本机暂不执行这类 Python 语法，请按步骤在自己的环境运行。")
        if isinstance(value, (int, float)) and (not math.isfinite(value) or abs(value) > 1e12):
            raise ValueError("示例数值超出教学计算范围。")
        if isinstance(value, (list, tuple, str)) and len(value) > 1000:
            raise ValueError("示例结果过长。")
        return value
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
            names[statement.targets[0].id] = expression(statement.value)
        elif (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call)
              and isinstance(statement.value.func, ast.Name) and statement.value.func.id == "print"
              and not statement.value.keywords):
            output.append(" ".join(str(expression(arg)) for arg in statement.value.args))
        else:
            raise ValueError("本机仅执行基础变量、列表、算术及汇总函数；其他示例请自行跟做。")
    if not output:
        raise ValueError("示例需用 print 输出结果。")
    return "\n".join(output)


def execute(practice):
    code, tool = practice.get("code", ""), practice.get("tool", "manual")
    result = {"status": "not_run", "output": "", "message": "未在本机执行，请按步骤跟做；下方预期结果仅供核对。"}
    if tool not in ("sql", "python") or not code.strip():
        return result
    try:
        if len(code) > 6000:
            raise ValueError("示例代码超过本机演示范围。")
        output = sql_example(code, practice.get("dataset", {})) if tool == "sql" else python_example(code)
        result.update(status="executed", output=output, message="本机实际运行结果 · 独立教学环境")
    except (ValueError, TypeError, SyntaxError, ArithmeticError, IndexError, sqlite3.Error) as exc:
        result["message"] = "未执行成功：" + str(exc)[:250]
    return result


def prepare(section):
    """Keep result provenance under application control, never trust model 'ran' claims."""
    section.setdefault("supplements", [])
    section.setdefault("tables", [])
    section.setdefault("practices", [])
    for practice in section["practices"]:
        practice["execution"] = execute(practice)
    return section
