---
id: w01-analyzing-nested-loops
title: Analyzing nested loops and hidden costs
week: 1
days: [3]
covers: ["3.2"]
topics: ["Complexity of loops, nested loops, recursion, common operations", "Big-O notation; time and space complexity", "Explain time/space complexity for each solution"]
minutes: 40
summary: A repeatable method for reading the complexity off code. Single, nested, dependent and logarithmic loops, plus the costs hidden inside built-ins.
---

## Why this matters
In interviews the follow-up is always "what's the complexity?" The fastest way to get it right is not memorisation but a mechanical procedure you can apply to any loop you meet.

## Core ideas
**The procedure**
1. Identify what the input size variable(s) are (`n`, `m`, …).
2. For each loop, ask: *how many times does the body run, as a function of the input?*
3. **Sequential** blocks **add**; **nested** blocks **multiply**.
4. Keep the dominant term, drop constants.
5. Then scan for **hidden loops** inside the body (slices, `in list`, `sum`, `sorted`, string building).

**Common shapes**

| Code shape | Iterations | Complexity |
|---|---|---|
| `for i in range(n)` | n | O(n) |
| loop, then another loop | n + n | O(n) |
| `for i in range(n): for j in range(n)` | n² | O(n²) |
| `for i in range(n): for j in range(i)` | n(n−1)/2 | O(n²) |
| `while i < n: i *= 2` | log₂ n | O(log n) |
| `for i in range(n): for j in range(m)` | n·m | O(n·m) |
| loop with a halving `while` inside | n·log n | O(n log n) |

**Early exits don't change the worst case.** A nested search that returns on the first match is still O(n²) in the worst case (no match).

**Hidden costs.** `a[i:]` copies (O(n)); `x in my_list` scans (O(n)); `sum(a)`, `max(a)`, `sorted(a)` inside a loop multiply the loop's cost; repeated `s += ch` can be O(n²) in the worst case.

**Space**: count what you allocate: a new list/dict that grows with the input is O(n); a counter is O(1).

## Worked examples
Count the real iterations and compare them with the formula:

```python
def count_single(n):
    c = 0
    for _ in range(n):
        c += 1
    return c

def count_nested(n):
    c = 0
    for _ in range(n):
        for _ in range(n):
            c += 1
    return c

def count_triangular(n):
    c = 0
    for i in range(n):
        for j in range(i):
            c += 1
    return c

def count_log(n):
    c, i = 0, 1
    while i < n:
        i *= 2
        c += 1
    return c

def count_two_inputs(n, m):
    c = 0
    for _ in range(n):
        for _ in range(m):
            c += 1
    return c

assert count_single(50) == 50
assert count_nested(50) == 2500 and count_nested(100) == 4 * count_nested(50)   # double n -> 4x work
assert count_triangular(50) == 50 * 49 // 2                                       # still O(n^2)
assert count_log(1024) == 10 and count_log(1025) == 11 and count_log(2 ** 20) == 20
assert count_two_inputs(7, 3) == 21
assert count_single(50) + count_single(50) == 100                                 # sequential: add
```

Early exit does not rescue the worst case, and hidden slices make "simple" code quadratic:

```python
def count_with_early_exit(a, target):
    c = 0
    for i in range(len(a)):
        for j in range(i + 1, len(a)):
            c += 1
            if a[i] + a[j] == target:
                return c
    return c

a = [1, 2, 3, 4, 5]
assert count_with_early_exit(a, 3) == 1        # best case: first pair
assert count_with_early_exit(a, 100) == 10     # worst case: all n(n-1)/2 pairs

def sum_suffixes_slow(a):                       # O(n^2): each slice copies, each sum scans
    return [sum(a[i:]) for i in range(len(a))]

def sum_suffixes_fast(a):                       # O(n): one backward pass
    out, total = [0] * len(a), 0
    for i in range(len(a) - 1, -1, -1):
        total += a[i]
        out[i] = total
    return out

x = list(range(1, 8))
assert sum_suffixes_slow(x) == sum_suffixes_fast(x) == [28, 27, 25, 22, 18, 13, 7]

def slice_cost(n):                              # elements copied by a[i:] for every i
    return sum(n - i for i in range(n))
assert slice_cost(100) == 5050
```

## Edge cases and common mistakes
- **Treating `range(i)` inside a loop as O(1).** The triangular loop is n²/2 → O(n²).
- **Ignoring the slice.** `for i in range(n): process(a[i:])` is quadratic even though it "looks like one loop".
- **Forgetting that `in` on a list is a loop.** `if x in seen_list` inside a loop is O(n²); use a set.
- **Reporting best-case.** Always state worst case unless asked.
- **Mixing up two input sizes.** Two different inputs → two letters.

## Practice
- For each of your Week 1 solutions, annotate every loop with its iteration count and write the final complexity.
- Write `count_*` helpers for: a loop that steps by 2, a `for` loop containing a `while j > 1: j //= 2` halving loop, and three sequential loops. Predict each count first, then check.
- Find and fix the hidden quadratic in: `result = ""; for ch in s: result = ch + result`.
- Take brute-force `has_duplicate` and state its time and space, then predict the set-based version's.

## Recall check
**Q:** Why is the "triangular" loop (`for j in range(i)`) still O(n²)?
**A:** It runs n(n−1)/2 times, which is ½n² − ½n; dropping constants and lower terms leaves O(n²).

**Q:** What does a loop `while i < n: i *= 2` cost and why?
**A:** O(log n): `i` doubles each step, so it reaches `n` after about log₂ n iterations.

**Q:** Name three operations that hide an O(n) loop.
**A:** Slicing (`a[i:]`), membership on a list (`x in lst`), and `sum`/`max`/`sorted` over a list: as well as repeated string concatenation.
