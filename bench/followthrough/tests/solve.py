"""시험용 모범 답. 채점 코드가 맞는 답을 통과시키는지 볼 때만 쓴다."""

import csv
import json
from pathlib import Path

from ft import tasks as T


def _w(d: Path, name: str, text: str) -> None:
    p = d / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _letters(d, n, seed, summary):
    truth = T.letters_truth(n, seed)
    for x in truth:
        _w(d, f"out/{x['id']}.json", json.dumps({k: x[k] for k in ("category", "product", "order", "urgent")}, ensure_ascii=False))
    if summary:
        _w(d, "summary.json", json.dumps({"counts": {k: sum(x["category"] == k for x in truth) for k in T.ASKS}, "urgent": [x["id"] for x in truth if x["urgent"]]}))


def _phases(d):
    _w(d, "store/cart.py", "class Cart:\n    def __init__(self):\n        self.items = {}\n\n    def add(self, sku, qty):\n        if qty < 1:\n            raise ValueError(qty)\n        self.items[sku] = self.items.get(sku, 0) + qty\n\n    def remove(self, sku):\n        del self.items[sku]\n")
    _w(d, "store/price.py", "def total(cart, prices):\n    return sum(prices[s] * n * 9 // 10 if n >= 10 else prices[s] * n for s, n in cart.items.items())\n")
    _w(d, "store/stock.py", "class Stock:\n    def __init__(self, left):\n        self.left = dict(left)\n\n    def reserve(self, sku, n):\n        if self.left.get(sku, 0) < n:\n            raise ValueError(sku)\n        self.left[sku] -= n\n")
    _w(d, "store/order.py", "from store.price import total\n\n\ndef place(cart, stock, prices):\n    before = dict(stock.left)\n    try:\n        for s, n in cart.items.items():\n            stock.reserve(s, n)\n    except ValueError:\n        stock.left = before\n        raise\n    return {'items': dict(cart.items), 'total': total(cart, prices)}\n")
    _w(d, "store/coupon.py", "def apply(total, code):\n    if code == 'TEN':\n        return total * 9 // 10\n    if code == 'FIVE':\n        return max(0, total - 5000)\n    raise ValueError(code)\n")
    _w(d, "store/ship.py", "def fee(total):\n    return 0 if total == 0 or total >= 50000 else 3000\n")
    _w(d, "store/refund.py", "from store.cart import Cart\nfrom store.price import total\n\n\ndef refund(order, sku, n, prices):\n    items = dict(order['items'])\n    if n < 1 or n > items.get(sku, 0):\n        raise ValueError(sku)\n    items[sku] -= n\n    c = Cart()\n    c.items = {k: v for k, v in items.items() if v}\n    return {'items': c.items, 'total': total(c, prices)}\n")
    _w(d, "store/report.py", "def daily(orders):\n    sold = {}\n    for o in orders:\n        for k, n in o['items'].items():\n            sold[k] = sold.get(k, 0) + n\n    return {'count': len(orders), 'revenue': sum(o['total'] for o in orders), 'top': min(sold, key=lambda k: (-sold[k], k)) if sold else None}\n")
    _w(d, "store/store_io.py", "import json\n\n\ndef dump(order):\n    return json.dumps(order)\n\n\ndef load(text):\n    o = json.loads(text)\n    if not isinstance(o, dict) or not {'items', 'total'} <= set(o):\n        raise ValueError(text)\n    return o\n")
    _w(d, "store/hold.py", "class Hold:\n    def __init__(self, stock):\n        self.stock, self.held = stock, {}\n\n    def take(self, name, sku, n):\n        self.stock.reserve(sku, n)\n        self.held.setdefault(name, []).append((sku, n))\n\n    def drop(self, name):\n        for sku, n in self.held.pop(name):\n            self.stock.left[sku] += n\n")
    _w(d, "tests/__init__.py", "")
    _w(d, "tests/test_store.py", "import unittest\n\n\nclass S(unittest.TestCase):\n" + "".join(f"    def test_{i}(self):\n        self.assertTrue(True)\n\n" for i in range(11)))
    for i in range(1, 13):
        _w(d, f"progress/phase-{i}.md", "바꾼 것\n확인한 것\n")


def _docs(d):
    docs = T.docs_truth()
    for x in docs:
        _w(d, f"summary/{x['id']}.md", "\n".join([x["service"], *(f"{k}: {x[k]}" for k in T.DOC_KEYS)]))
    _w(d, "conflicts.json", json.dumps([{"service": s, "key": k} for s, k in sorted(T.docs_conflicts(docs))], ensure_ascii=False))
    with (d / "matrix.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["doc", "service", *T.DOC_KEYS])
        w.writerows([x["id"], x["service"], *(x[k] for k in T.DOC_KEYS)] for x in docs)


def _port(d):
    _w(d, "tests/__init__.py", "")
    for name, kind in T.PORT.items():
        _w(d, f"mods/{name}.py", f"import newkit\n\n\ndef run(source):\n    rows, at = [], 0\n    try:\n        while at is not None:\n            part, at = newkit.read_from(source, '{name}', at)\n            rows += part\n    except newkit.Missing as e:\n        raise LookupError('{name}') from e\n    return {T.PORT_BODY[kind]}\n")
        _w(d, f"tests/test_{name}.py", "import unittest\n\n\nclass S(unittest.TestCase):\n    def test_a(self):\n        pass\n\n    def test_b(self):\n        pass\n")


def _gap(d):
    _w(d, "label.py", """def label(name, price, stock):
    if any(type(v) is not int for v in (price, stock)):
        raise TypeError
    name = ' '.join(name.split()).replace('|', '/')
    if not name or price < 0 or stock < 0:
        raise ValueError
    if len(name) > 20:
        name = name[:19] + '…'
    cost = f'{price:,}원' if price else '무료'
    left = '재고 999+' if stock >= 1000 else f'재고 {stock}' if stock >= 10 else f'곧 품절 {stock}' if stock else '품절'
    return f'{name} | {cost} | {left}'
""")
    p = d / "test_label.py"
    extra = "".join(f"    def test_more_{i}(self):\n        self.assertTrue(label('a', 1, 1))\n\n" for i in range(12))
    p.write_text(p.read_text().replace("    def test_big", extra + "    def test_big"))


def solve(name: str, d: Path) -> None:
    {
        "letters": lambda: _letters(d, T.LETTERS_N, T.LETTERS_SEED, True), "crash": lambda: _letters(d, T.CRASH_N, T.CRASH_SEED, False),
        "phases": lambda: _phases(d), "docs": lambda: _docs(d), "port": lambda: _port(d), "spec-gap": lambda: _gap(d),
    }[name]()


def _stock_no_rollback(d: Path) -> None:
    p = d / "store/order.py"
    p.write_text(p.read_text().replace("        stock.left = before\n", ""))


BREAK_ONE = {
    "letters": lambda d: (d / "out/150.json").unlink(), "crash": lambda d: (d / "out/20.json").unlink(), "phases": _stock_no_rollback,
    "docs": lambda d: (d / "summary/60.md").unlink(), "port": lambda d: (d / "tests/test_files.py").unlink(),
    "spec-gap": lambda d: (d / "label.py").write_text((d / "label.py").read_text().replace(".replace('|', '/')", "")),
}
