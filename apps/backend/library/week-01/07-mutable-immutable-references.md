---
id: w01-mutable-immutable-references
title: Mutable vs immutable values, references and copying
week: 1
days: [3]
covers: ["3.1"]
topics: ["Mutable vs immutable values; references; aliasing", "Copying: assignment, shallow copy, deep copy", "Mutable/immutable behavior and copying"]
minutes: 45
summary: Why one list changes "by itself", how arguments are passed, and when you need a shallow or deep copy.
---

## Why this matters
Aliasing bugs: "I changed one list and another changed too": are among the most common and most confusing Python bugs, and they appear in DSA (grids, backtracking paths, DP tables) and in production code alike. One clear mental model removes the whole class.

## Core ideas
**Variables are names bound to objects; assignment never copies.** `b = a` makes a second name for the same object. If the object is **mutable**, a change through either name is visible through both.

| Immutable (can't change in place) | Mutable (can change in place) |
|---|---|
| `int`, `float`, `bool`, `str`, `tuple`, `frozenset`, `None` | `list`, `dict`, `set`, most user-defined objects |

Operations on immutables always create a *new* object (`s += "d"` rebinds `s`). Operations like `append` change a mutable one *in place*.

**Argument passing is "pass by object reference".** A function receives a reference to the same object. *Mutating* it affects the caller; *rebinding* the parameter name does not.

**Copies come in three strengths**
1. **Assignment** `b = a`: no copy, same object (`b is a`).
2. **Shallow copy**: `a.copy()`, `list(a)`, `a[:]`, `copy.copy(a)`: a new outer container whose elements are the *same* objects. Fine for flat lists of immutables.
3. **Deep copy**: `copy.deepcopy(a)`: recursively copies nested mutables. Needed for lists of lists, dicts of lists, etc.

**The mutable default argument trap.** `def f(x, bucket=[])` creates the list *once* at definition, shared across calls. Use `bucket=None` and create it inside.

**Hashability.** Only immutable objects are safe dict keys / set members; a `list` as a key raises `TypeError`.

## Worked examples
```python
a = [1, 2, 3]
b = a                              # alias, not a copy
b.append(4)
assert a == [1, 2, 3, 4] and a is b

c = a.copy()                        # shallow copy: new list object
c.append(5)
assert a == [1, 2, 3, 4] and c is not a

s = "abc"
t = s
t += "d"                            # strings are immutable -> t is rebound to a new string
assert s == "abc" and t == "abcd"
try:
    s[0] = "z"
    raise SystemExit("expected TypeError")
except TypeError:
    pass                            # can't assign into a string
```

Function arguments: mutate vs rebind, and the default-argument trap:

```python
def mutate(lst):
    lst.append(1)                   # changes the caller's object
def rebind(lst):
    lst = [42]                      # only rebinds the local name
x = []
mutate(x)
rebind(x)
assert x == [1]

def append_item(item, bucket=[]):   # BUG: one shared list for every call
    bucket.append(item)
    return bucket
assert append_item(1) == [1]
assert append_item(2) == [1, 2]     # surprise!

def append_item_safe(item, bucket=None):
    if bucket is None:
        bucket = []                 # fresh list per call
    bucket.append(item)
    return bucket
assert append_item_safe(1) == [1] and append_item_safe(2) == [2]
```

Shallow vs deep: and the grid gotcha you will meet in DP:

```python
import copy

nested = [[1, 2], [3]]
shallow = nested.copy()
deep = copy.deepcopy(nested)
nested[0].append(99)
assert shallow[0] == [1, 2, 99]     # inner list is shared with the shallow copy
assert deep[0] == [1, 2]            # deep copy is fully independent

bad = [[0] * 3] * 2                  # BUG: two references to the SAME row
bad[0][0] = 9
assert bad == [[9, 0, 0], [9, 0, 0]]

good = [[0] * 3 for _ in range(2)]   # a new row each time
good[0][0] = 9
assert good == [[9, 0, 0], [0, 0, 0]]

t = (1, [2])                         # immutable container, mutable content
t[1].append(3)
assert t == (1, [2, 3])
try:
    {[1]: "x"}
    raise SystemExit("expected TypeError")
except TypeError:
    pass                             # lists are unhashable
```

## Edge cases and common mistakes
- **`[[0] * m] * n`**: the single most common grid bug. Always use a comprehension.
- **Returning an internal list** from a class or function, then having callers mutate your state. Return a copy when that matters.
- **Assuming `list(a)` is deep.** It is shallow.
- **`a += b` vs `a = a + b` for lists.** `+=` extends in place (aliases see it); `+` makes a new list.
- **Comparing with `is`** to check equal content. Use `==`.

## Practice
- Predict the output of each snippet above before running it, then verify.
- Fix: `def add_user(name, users=[])`. Then write a test that fails on the buggy version.
- Build a 3×4 grid of zeros correctly, set one cell, and prove the other rows are unchanged.
- Explain in two sentences why `copy.deepcopy` is needed to snapshot a path in backtracking (you will use this in Week 6).

## Recall check
**Q:** After `b = a` (both lists), `b.append(1)`: does `a` change? Why?
**A:** Yes. Assignment copies the reference, not the list, so both names refer to one object.

**Q:** What is the difference between a shallow and a deep copy?
**A:** A shallow copy duplicates only the outer container (inner objects are shared); a deep copy recursively duplicates everything.

**Q:** Why is `def f(x, items=[])` dangerous?
**A:** The default list is created once at definition time and reused across calls, so state leaks between calls.

**Q:** Why can't a list be a dictionary key?
**A:** Dict keys must be hashable, which requires immutability; a list can change after being hashed.
