---
id: w01-big-o
title: Big-O intuition: time and space complexity
week: 1
days: [1, 2]
covers: ["1.2", "2.1"]
topics: ["Big-O notation; time and space complexity", "Best, average, worst-case analysis", "Amortized analysis"]
minutes: 50
summary: How to reason about how an algorithm's cost grows with input size, and the costs of the operations you use every day.
---

## Why this matters
"It works on my test" is not engineering. Big-O tells you whether a solution will still work when the input is 1,000× bigger. It is also the shared language of every interview and design review: you will be asked "what's the time and space complexity?" about *every* solution from now on.

## Core ideas
**Big-O describes growth, not seconds.** It answers: *if I double the input, what happens to the work?*

| Class | Name | Double the input → | Typical example |
|---|---|---|---|
| O(1) | constant | same work | index into a list, dict lookup (average) |
| O(log n) | logarithmic | +1 step | binary search |
| O(n) | linear | 2× work | scan a list once |
| O(n log n) | linearithmic | a bit over 2× | good sorting (merge sort, Timsort) |
| O(n²) | quadratic | 4× work | two nested loops over the input |
| O(2ⁿ) | exponential | squares the work | naive recursive Fibonacci, all subsets |
| O(n!) | factorial | explodes | all permutations |

**Simplification rules.** (1) Drop constants: 3n and n/2 are both O(n). (2) Keep only the dominant term: n² + n + 100 is O(n²). (3) Different inputs get different letters: looping over `a` then `b` is O(a + b), nested is O(a·b).

**Best, average and worst case.** Searching a list for `x`: best case O(1) (it is first), worst case O(n) (last or absent). Unless told otherwise, interviews mean the **worst case**.

**Space complexity** is the *extra* memory you use beyond the input: a few variables is O(1); a copy of the input or a dict of all items is O(n); a recursion that goes n levels deep uses O(n) call-stack space.

**Amortized cost.** Python's `list.append` is occasionally expensive (the array must grow and copy) but cheap on average: **amortized O(1)**.

**Costs you should know cold (CPython):**

| Operation | Cost |
|---|---|
| `lst[i]`, `len(lst)`, `lst.append(x)`, `lst.pop()` | O(1) (append amortized) |
| `lst.insert(0, x)`, `lst.pop(0)`, `del lst[i]` | O(n): everything shifts |
| `x in lst`, `lst.index(x)`, `lst.count(x)` | O(n) |
| `x in set` / `x in dict`, `d[k]` | O(1) average |
| `sorted(lst)`, `lst.sort()` | O(n log n) |
| `a[i:j]` (slice) | O(j − i): it copies |

## Worked examples
Count *steps* instead of seconds. It is exact and never flaky:

```python
def linear_search_steps(items, target):
    steps = 0
    for x in items:
        steps += 1
        if x == target:
            break
    return steps

def binary_search_steps(items, target):
    lo, hi, steps = 0, len(items) - 1, 0
    while lo <= hi:
        steps += 1
        mid = (lo + hi) // 2
        if items[mid] == target:
            return steps
        if items[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return steps

for n in (10, 100, 1000, 10_000):
    data = list(range(n))
    worst = n - 1
    assert linear_search_steps(data, worst) == n                # O(n): grows with n
    assert binary_search_steps(data, worst) <= n.bit_length()   # O(log n): ~log2(n)
```

Why "amortized O(1)" is true: simulate a dynamic array that doubles when full:

```python
def appends_with_doubling(n):
    capacity, size, copies = 1, 0, 0
    for _ in range(n):
        if size == capacity:
            copies += size          # copy every element to the bigger array
            capacity *= 2
        size += 1
    return copies

assert appends_with_doubling(1024) == 1023          # 1+2+4+...+512
assert appends_with_doubling(1024) < 2 * 1024       # total copying < 2n  ->  O(1) per append, amortized
```

How fast growth really is:

```python
import math
n = 1_000_000
assert round(math.log2(n)) == 20                  # binary search: ~20 steps for a million items
assert n * round(math.log2(n)) == 20_000_000      # n log n: 20 million
assert n * n == 10**12                            # n^2: a trillion: this is why nested loops fail at scale
```

## Edge cases and common mistakes
- **Counting lines instead of growth.** Three sequential loops over n is O(3n) = O(n), not O(n³).
- **Forgetting hidden loops.** `x in my_list`, `sum(a)`, slicing and string `+=` inside a loop all hide O(n) work.
- **Saying "O(n)" for the average when the question asks for worst case** (and vice versa). State which one.
- **Ignoring space.** A recursive solution can be O(n) space just from the call stack.
- **Confusing input size.** For a number `n`, the input size can mean its *value* or its *number of digits*. Say which.

## Practice
- For each of your Day 1 and Day 2 solutions, write `# Time: O(?)  Space: O(?)` and justify it in one sentence.
- Write `count_steps` versions of: a single loop, a nested loop, and a loop that halves `n`. Verify they match n, n², and log₂ n.
- Rank from fastest to slowest growth: `n!`, `n²`, `log n`, `2ⁿ`, `n`, `n log n`, `1`.
- Without running it, decide the complexity of `for x in a: if x in b: ...` when `b` is a list, then when `b` is a set.

## Recall check
**Q:** What does O(n log n) mean in plain words, and which familiar algorithm achieves it?
**A:** The work grows slightly faster than linearly. Roughly n times log n. Efficient comparison sorting (merge sort, Timsort behind `sorted`) is the standard example.

**Q:** Why is `list.append` called amortized O(1) although some appends are O(n)?
**A:** The expensive resize happens rarely (capacity doubles), so the total copying across n appends is under 2n, i.e. constant per append on average.

**Q:** What is the space complexity of a recursive function that recurses n levels deep without allocating anything else?
**A:** O(n), because each active call occupies a stack frame.

**Q:** `a` has n items and `b` has m items. What is the complexity of looping over `a`, and for each item looping over all of `b`?
**A:** O(n · m): different inputs keep different letters.
