"""Small exact calculator. Parse a limited numeric grammar, never execute model text."""
import ast
from fractions import Fraction
import math
import operator
import re

_BINARY = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
           ast.Div: operator.truediv, ast.Mod: operator.mod}
_FUNCTIONS = {"comb": math.comb, "perm": math.perm, "gcd": math.gcd, "lcm": math.lcm,
              "factorial": math.factorial}
_OPERATORS = str.maketrans({"×": "*", "÷": "/", "−": "-", "^": "**"})


def calculate(expression):
    if len(expression) > 320:
        raise ValueError("Expression too long.")
    source = expression.strip().lower().translate(_OPERATORS)
    if not re.fullmatch(r"[0-9a-z., ()+*/%\-]+", source):
        raise ValueError("Use a numeric expression.")
    try:
        tree = ast.parse(source, mode="eval")
    except (SyntaxError, RecursionError, ValueError):
        raise ValueError("Invalid numeric expression.") from None
    if sum(1 for _ in ast.walk(tree)) > 96:
        raise ValueError("Expression too complex.")

    def visit(node):
        if isinstance(node, ast.Constant):
            token = ast.get_source_segment(source, node)
            if not re.fullmatch(r"(?:\d+\.?\d*|\.\d+)", token):
                raise ValueError("Use ordinary decimal numbers.")
            value = Fraction(token)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            n = visit(node.operand)
            value = -n if isinstance(node.op, ast.USub) else n
        elif isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            a, b = visit(node.left), visit(node.right)
            value = _BINARY[type(node.op)](a, b)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            a, b = visit(node.left), visit(node.right)
            if b.denominator != 1 or abs(b) > 256:
                raise ValueError("Use an integer exponent between -256 and 256.")
            value = a ** int(b)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS:
            if node.keywords or len(node.args) != (1 if node.func.id == "factorial" else 2):
                raise ValueError("Check the number of arguments.")
            args = [visit(arg) for arg in node.args]
            if any(n.denominator != 1 or not 0 <= n <= 300 for n in args):
                raise ValueError("Function arguments must be integers between 0 and 300.")
            value = Fraction(_FUNCTIONS[node.func.id](*map(int, args)))
        else:
            raise ValueError("Unsupported expression.")
        if max(value.numerator.bit_length(), value.denominator.bit_length()) > 2048:
            raise ValueError("Result too large.")
        return value

    try:
        return visit(tree.body)
    except ArithmeticError:
        raise ValueError("Undefined arithmetic operation.") from None


# Match the entire request. Never treat digits embedded in prose, file names or
# code as a request to replace the model's answer.
_REQUEST = re.compile(
    r"(?:(?:what is|what's|calculate|compute|evaluate|how much is)\s+)?"
    r"(?P<expression>.+?)(?:[?.!,]\s*|\s+)"
    r"(?:please )?(?:(?:return|give|output|reply with) )?(?P<only>only |just )?"
    r"(?:the )?(?:exact |reduced )*(?P<format>integer|fraction|number|result|answer)"
    r"(?P<suffix> only)?(?: without commas)?[.!]?", re.I)


def _display(value):
    """Use a decimal only if it terminates within 12 places. Never round the result."""
    if value.denominator == 1:
        return str(value.numerator)
    scaled, rest = divmod(abs(value.numerator) * 10**12, value.denominator)
    if rest:
        return str(value)
    digits = str(scaled).zfill(13)
    return ("-" if value < 0 else "") + digits[:-12] + "." + digits[-12:].rstrip("0")


def exact_answer(question, *, standalone=True):
    """Handle a complete calculation, leaving explanations and ambiguous inputs to the model."""
    if len(question) > 500:
        return None
    text = " ".join(question.lower().split())
    m = _REQUEST.fullmatch(text)
    if m and (m["only"] or m["suffix"]):
        expr = m["expression"]
    elif standalone:
        m = None
        expr = re.sub(r"^(?:please )?(?:what is|what['’]s|calculate|compute|evaluate|how much is) ", "", text)
        expr = expr.removesuffix("?").removesuffix("=").strip()
        if (re.fullmatch(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}", expr)
                or re.search(r"\d{3,}-\d{3,}|(?<![\d.])0\d", expr)
                or ("%" in expr and not re.fullmatch(r"[\d.]+% of [\d.]+", expr))):
            return None
    else:
        return None
    expression = expr
    if remainder := re.fullmatch(r"(?:the )?remainder when (.+) is divided by (.+)", expr):
        expr = f"({remainder[1]}) % ({remainder[2]})"
    if percent := re.fullmatch(r"([\d.]+)% of ([\d.]+)", expr):
        expr = f"{percent[1]} * {percent[2]} / 100"
    if not re.search(r"[+*/×÷^%()]|\d\s*[-−]", expr):
        return None
    try:
        result = calculate(expr)
    except ValueError:
        return None
    if m is None:
        if percent:
            return f"{percent[1]}% of {percent[2]} = ({percent[1]} ÷ 100) × {percent[2]} = **{_display(result)}**"
        return f"`{expression}` = **{_display(result)}**"
    if result.denominator != 1 and m["format"] == "integer":
        return None
    return str(result) if m["format"] == "fraction" else _display(result)


def relevant(question):
    """Only add calculator instructions when a question involves numerical work."""
    text = question[:2000].strip().lower()
    if re.fullmatch(r"(?:(?:please|calculate|compute|what is|what's) )*"
                    r"\d{1,3}\s*(?:[+*/×÷-]|% of)\s*\d{1,3}[?.!]?", text):
        return False
    text = re.sub(r"\b\d{4}-\d\d-\d\d\b", "", text)
    return bool(re.search(r"\b(?:calculate|compute|probability|odds|expected value|"
                          r"permutations?|combinations?|how many (?:ways|distinct)|"
                          r"factorial|remainder|compound interest)\b", text)
                or re.search(r"\d\s*[-+*/×÷^%]\s*\d", text))


_SUPERSCRIPTS = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_POWERS = str.maketrans(_SUPERSCRIPTS, "0123456789")


def discrepancies(text):
    """Check only complete, exact, integer/rational equalities. Skip code and approximations."""
    if "=" not in text:
        return []
    errors = []
    checked = 0
    fence = ""
    for line in text[:24000].splitlines():
        line = line.strip()
        if fence:
            if line.startswith(fence):
                fence = ""
            continue
        if line.startswith(("```", "~~~")):
            fence = line[:3]
            continue
        if "=" not in line or "`" in line:
            continue
        # Keep each whole mathematical clause. Matching substrings could mistake
        # the tail of "x + 1 = 5" for a standalone false equation.
        for part in re.split(r"\$+|\\[()\[\]]|[;，。]|(?<!\d):\s+|,\s+|\.\s+|\b(?:then|so|thus|since|because)\s+", line):
            if "=" not in part or len(part) > 300:
                continue
            part = part.strip().rstrip(".,").strip()
            if not part or re.search(r"\d\.\d|\d,\d|==", part):
                continue
            expr = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: "^" + m[0].translate(_POWERS), part)
            expr = re.sub(r"\\(?:left|right)\b", "", expr)
            expr = re.sub(r"\\(?:cdot|times)\b|·", "*", expr).replace(r"\div", "/")
            expr = re.sub(r"\^\{(\d+)\}", r"^\1", expr)
            expr = re.sub(r"\\[dt]?frac\{(\d+)\}\{(\d+)\}", r"(\1/\2)", expr)
            if not re.fullmatch(r"[0-9 ()^+*/×÷−=\-]+", expr) or not re.search(r"[+*/×÷^−-]", expr):
                continue
            checked += 1
            if checked > 16:
                return errors
            sides = expr.split("=")
            try:
                values = [calculate(s) for s in sides]
            except ValueError:
                continue
            if len(set(values)) > 1 and all(len(str(v)) < 80 for v in values):
                errors.append(f"{part} gives unequal values ({' vs '.join(map(str, values))}).")
                if len(errors) == 3:
                    return errors
    return errors
