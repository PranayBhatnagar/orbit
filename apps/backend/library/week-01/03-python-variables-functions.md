---
id: w01-python-vars-functions
title: Python variables, types and functions
week: 1
days: [1, 2]
covers: ["1.3"]
topics: ["Language fundamentals: variables, types, operators, conditionals, loops, functions", "Python built-in types and data structures"]
minutes: 40
summary: Names and objects, the core types, operators, conditionals, and how to write small, correct functions.
---

## Why this matters
Every DSA solution, API endpoint and AI script in the next 30 weeks is Python. Most beginner bugs are not algorithm bugs; they are misunderstandings of how names, types, truthiness and function scope behave. Get these right once.

## Core ideas
**Names point at objects.** `x = 7` does not "put 7 in a box called x"; it makes the name `x` refer to an int object. `y = x` makes a second name for the *same* object. Because ints are immutable, `y += 1` rebinds `y` to a new object and `x` is untouched.

**Core types:** `int`, `float`, `str`, `bool`, `None`, and the containers `list`, `tuple`, `dict`, `set`. Check with `type(v)` or `isinstance(v, int)`.

**Operators worth memorising**
- `/` true division (always float), `//` floor division, `%` remainder, `**` power. `-7 // 2` is `-4` (floors toward −∞).
- `and`, `or`, `not`: and `or`/`and` return one of their operands: `None or "default"` is `"default"`.
- `==` compares values, `is` compares identity. Use `is` only for `None` (`x is None`).
- Floats are binary approximations: `0.1 + 0.2 != 0.3`. Compare with a tolerance.

**Truthiness.** Falsy: `0`, `0.0`, `""`, `[]`, `{}`, `set()`, `None`, `False`. Everything else is truthy. Including the *string* `"0"`.

**Functions.** `def name(params): ...`. A function with no `return` returns `None`. Default values are evaluated **once**, at definition time (see the mutability lesson for the classic trap). Use keyword arguments for clarity, f-strings for formatting, and type hints as documentation: `def f(n: int) -> str:`.

**Scope.** Assigning to a name inside a function creates a *local* name; it does not change a global of the same name.

## Worked examples
```python
x = 7
y = x
y += 1
assert (x, y) == (7, 8)                       # ints are immutable: y was rebound, x untouched

assert 7 // 2 == 3 and -7 // 2 == -4 and 7 % 3 == 1 and 2 ** 10 == 1024
assert 7 / 2 == 3.5 and type(7 / 2) is float
assert type(3) is int and type(3.0) is float and type("a") is str
assert type(None).__name__ == "NoneType"

assert 0.1 + 0.2 != 0.3                       # floating-point surprise
assert abs((0.1 + 0.2) - 0.3) < 1e-9          # compare with a tolerance

assert bool([]) is False and bool("0") is True and bool(0.0) is False
assert (None or "default") == "default" and (0 or 5) == 5 and ("a" and "b") == "b"
```

```python
def classify(n: int) -> str:
    if n < 0:
        return "negative"
    elif n == 0:
        return "zero"
    return "positive"

assert [classify(v) for v in (-1, 0, 5)] == ["negative", "zero", "positive"]

def no_return():
    pass
assert no_return() is None                     # no return statement -> None

def greet(name, punctuation="!"):
    return f"Hello, {name}{punctuation}"

assert greet("Orbit") == "Hello, Orbit!"
assert greet("Orbit", punctuation="?") == "Hello, Orbit?"

total = 10
def shadow():
    total = 1                                   # a NEW local name
    return total
assert shadow() == 1 and total == 10            # the global is unchanged
```

## Edge cases and common mistakes
- **`is` vs `==`.** `a == b` for values; reserve `is` for `None`/identity checks.
- **Integer division on negatives.** `-7 // 2` is `-4`, not `-3`; `int(-7 / 2)` is `-3`. Know which one you want.
- **Truthiness traps.** `if not nums:` is true for `[]` *and* `None`; if the difference matters, write `if nums is None`.
- **Forgetting `return`.** A function that prints a result but does not return it gives `None` to the caller.
- **Float equality.** Never test floats with `==` unless they are exactly representable.

## Practice
- Write `is_even(n)`, `clamp(value, lo, hi)`, and `average(nums)` (decide what to do for an empty list and write the decision as a test).
- Predict, then run: `print(bool("False"), bool([0]), 3 or 5, 0 or 5, "" and 9)`.
- Write a function with a default argument and call it three ways (positional, keyword, default).
- Explain aloud why `y = x; y += 1` leaves `x` alone for ints but not for lists (you'll prove it in the mutability lesson).

## Recall check
**Q:** After `a = 5; b = a; b += 1`, what are `a` and `b`, and why?
**A:** `a` is 5 and `b` is 6. Ints are immutable, so `+=` rebinds `b` to a new int object; `a` still names the old one.

**Q:** What does `-7 // 2` evaluate to?
**A:** `-4`. Floor division rounds toward negative infinity.

**Q:** What does a function return if it has no `return` statement?
**A:** `None`.

**Q:** When is `is` the right comparison?
**A:** For identity checks, practically only `x is None` / `x is not None`.
