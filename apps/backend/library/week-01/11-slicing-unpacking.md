---
id: w01-slicing-unpacking
title: Python slicing, unpacking and comprehensions
week: 1
days: [4]
covers: ["4.2"]
topics: ["Comprehensions, slicing and unpacking"]
minutes: 40
summary: The syntax that makes Python solutions short. And the performance costs hiding behind it.
---

## Why this matters
Idiomatic slicing and unpacking make your solutions shorter and less error-prone (`a, b = b, a`, `a[::-1]`, `first, *rest = items`). They also quietly copy data, which matters the moment you reason about complexity.

## Core ideas
**Slicing: `seq[start:stop:step]`**
- `start` inclusive, `stop` exclusive; both optional; negatives count from the end.
- Out-of-range bounds are clamped. Slices **never raise**.
- A slice **creates a new object** (shallow copy): O(length of slice).
- `a[::-1]` reverses; `a[:]` copies; slice assignment `a[i:j] = [...]` replaces a range; `del a[::2]` deletes every other element.

**Unpacking**
- Tuple unpacking: `x, y = 1, 2`; swap with `x, y = y, x`.
- Star unpacking collects "the rest": `first, *rest = items`, `*init, last = items`, `head, *mid, tail = items`.
- Unpack into calls: `f(*args)` for positional, `f(**kwargs)` for keyword; merge dicts with `{**a, **b}`.
- Unpack in loops: `for i, (name, score) in enumerate(pairs):`.

**Comprehensions** build collections from loops in one expression: `[expr for x in it if cond]`, `{k: v for ...}`, `{x for ...}`. Use them for simple transform/filter; switch to a loop when logic gets nested.

**Complexity reminder.** `a[i:]` inside a loop over `i` copies n + (n−1) + … elements → O(n²). Use indexes, not slices, when you only need a window.

## Worked examples
```python
a = list(range(10))
assert a[2:5] == [2, 3, 4] and a[:3] == [0, 1, 2] and a[7:] == [7, 8, 9] and a[-3:] == [7, 8, 9]
assert a[::2] == [0, 2, 4, 6, 8] and a[::-1] == list(reversed(a))
assert a[8:20] == [8, 9] and a[5:2] == []                 # clamped / empty, never an error
assert "abcdef"[1:-1] == "bcde" and "abcdef"[::-1] == "fedcba"

b = a[:]                                                  # shallow copy
b[0] = 99
assert a[0] == 0

c = [1, 2, 3, 4, 5]
c[1:3] = [20, 30, 40]                                     # slice assignment can change the length
assert c == [1, 20, 30, 40, 4, 5]
del c[::2]
assert c == [20, 40, 5]
```

```python
x, y = 1, 2
x, y = y, x
assert (x, y) == (2, 1)

first, *rest = [10, 20, 30]
assert first == 10 and rest == [20, 30]
*init, last = [10, 20, 30]
assert init == [10, 20] and last == 30
head, *mid, tail = "abcde"
assert (head, mid, tail) == ("a", ["b", "c", "d"], "e")

pairs = [(1, "a"), (2, "b")]
assert [f"{n}{ch}" for n, ch in pairs] == ["1a", "2b"]
for i, (n, ch) in enumerate(pairs):
    assert (i, n, ch) in [(0, 1, "a"), (1, 2, "b")]

def add3(a, b, c):
    return a + b + c
assert add3(*[1, 2, 3]) == 6 and add3(**{"a": 1, "b": 2, "c": 3}) == 6
assert {**{"a": 1}, **{"b": 2}} == {"a": 1, "b": 2}

assert [v * v for v in range(5) if v % 2 == 0] == [0, 4, 16]
assert {ch: i for i, ch in enumerate("abc")} == {"a": 0, "b": 1, "c": 2}
assert list(zip("ab", [1, 2, 3])) == [("a", 1), ("b", 2)]       # zip stops at the shorter

def slice_cost(n):                                        # elements copied by a[i:] for every i
    return sum(n - i for i in range(n))
assert slice_cost(100) == 5050                            # quadratic: avoid slicing inside loops
```

## Edge cases and common mistakes
- **Thinking `a[:]` is free.** It is O(n) time and space.
- **Slicing in a loop to "shrink" the problem** (`sum_list(a[1:])`): quadratic. Pass indexes instead.
- **Off-by-one on `stop`.** `a[2:5]` has 3 elements (indexes 2, 3, 4).
- **Star-unpacking an empty sequence**. `first, *rest = []` raises `ValueError`; `*rest` alone is fine (`rest == []`).
- **Dense one-line comprehensions** with several `for`/`if` clauses: readable code beats clever code.

## Practice
- Without running: what are `a[-2:]`, `a[::-2]`, `a[1:-1]`, `"hello"[::-1][:2]`?
- Rewrite `reverse_in_place` using slice assignment (`a[:] = a[::-1]`) and state why it is *not* O(1) space.
- Use unpacking to rotate left by one: `a = a[1:] + a[:1]`: state complexity and an in-place alternative.
- Replace three `for` loops from earlier lessons with comprehensions where it improves clarity. And leave one as a loop on purpose.

## Recall check
**Q:** What does `a[::-1]` do, and what does it cost?
**A:** It returns a reversed copy, costing O(n) time and O(n) extra space.

**Q:** Why do slices not raise `IndexError` for out-of-range bounds?
**A:** Slice bounds are clamped to the sequence length; an empty result is returned if nothing remains.

**Q:** What does `first, *rest = [10, 20, 30]` assign?
**A:** `first = 10` and `rest = [20, 30]`.
