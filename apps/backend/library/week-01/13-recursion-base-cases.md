---
id: w01-recursion-base-cases
title: Recursion: base cases and the call stack
week: 1
days: [5]
covers: ["5.1"]
topics: ["Recursion, base cases, recursive calls, call stack"]
minutes: 45
summary: Think of a problem as "do one step, then solve a smaller version": and learn to trace the stack so you never write infinite recursion.
---

## Why this matters
Recursion is the engine behind trees, graphs, backtracking and dynamic programming. All coming in later weeks. If you can trace a simple recursive call by hand now, those topics become variations on one idea instead of new magic.

## Core ideas
**A recursive function has exactly two parts**
1. **Base case**: the smallest input you can answer directly. *Without it, the function never stops.*
2. **Recursive case**: express the answer using the answer to a **strictly smaller** input, and make sure each call moves toward the base case.

**The call stack.** Each call gets a stack frame holding its own parameters and local variables. Calls pile up until the base case returns, then results flow back up as frames pop. Depth = number of pending calls.

**Costs.** Time = (number of calls) × (work per call). Space = the maximum stack depth (O(n) for a linear chain). Python limits depth (default about 1,000) and raises `RecursionError` beyond it.

**How to write one. The checklist**
1. What is the smallest case, and what is its answer? (base)
2. If I magically had the answer for a smaller input, how would I get the answer for this one? (recursive step)
3. Does every call get strictly closer to the base case?

**Recursion vs iteration.** Anything recursive can be a loop (with an explicit stack if needed). Recursion wins when the problem is naturally self-similar (trees, subsets); loops win for simple linear scans (no stack cost).

**Warning sign: repeated work.** Naive Fibonacci recomputes the same values exponentially many times. The motivation for memoization in Week 13.

## Worked examples
```python
def factorial(n):
    if n <= 1:                   # base case
        return 1
    return n * factorial(n - 1)  # smaller input, one step of work
assert factorial(5) == 120 and factorial(0) == 1

def sum_list(a):
    if not a:                    # base: empty list sums to 0
        return 0
    return a[0] + sum_list(a[1:])   # NOTE: slicing copies -> O(n^2); fine for learning
assert sum_list([1, 2, 3, 4]) == 10 and sum_list([]) == 0

def reverse_str(s):
    if len(s) <= 1:
        return s
    return reverse_str(s[1:]) + s[0]
assert reverse_str("abcd") == "dcba"

def power(base, exp):            # fast exponentiation: O(log exp) calls
    if exp == 0:
        return 1
    half = power(base, exp // 2)
    return half * half if exp % 2 == 0 else half * half * base
assert power(2, 10) == 1024 and power(3, 0) == 1 and power(5, 3) == 125
```

Tracing the stack, the missing-base-case failure, and recursion depth:

```python
def countdown(n, trace=None):
    trace = [] if trace is None else trace
    if n == 0:
        trace.append("liftoff")
        return trace
    trace.append(n)
    return countdown(n - 1, trace)
assert countdown(3) == [3, 2, 1, "liftoff"]

def no_base(n):                   # BUG: nothing ever stops it
    return no_base(n - 1)
try:
    no_base(5)
    raise SystemExit("expected RecursionError")
except RecursionError:
    pass                           # the stack overflowed instead of looping forever

import sys
assert sys.getrecursionlimit() >= 1000

def depth(n):
    return 0 if n == 0 else 1 + depth(n - 1)
assert depth(500) == 500           # O(n) stack space

calls = 0
def fib(n):
    global calls
    calls += 1
    return n if n < 2 else fib(n - 1) + fib(n - 2)
assert fib(15) == 610 and calls == 1973     # ~2^n growth: repeated work everywhere
```

## Edge cases and common mistakes
- **Missing or unreachable base case** → `RecursionError`. Test the smallest inputs first (`0`, `[]`, `""`).
- **Not shrinking the input** (e.g. recursing on `n` instead of `n - 1`).
- **Wrong return in the recursive case**. Forgetting to `return` the recursive call gives `None`.
- **Mutable default argument for accumulators** (use `None` and create inside, as in `countdown`).
- **Ignoring stack depth.** Recursing 100,000 levels deep will fail in Python; use a loop.
- **Slicing in the recursive call** hides an O(n) copy per call. Pass an index instead once you're comfortable.

## Practice
- Write recursively, each with asserts for the empty/smallest case: `sum_digits(n)`, `is_palindrome(s)`, `count_down(n)`, `max_of(list)`.
- Draw (on paper) the stack for `factorial(4)`: every call, what it waits for, and the order values return.
- Predict `calls` for `fib(5)` and `fib(6)`, then count them with code.
- Rewrite `sum_list` with an index parameter (`def helper(i)`) to remove the slice cost, and state its new complexity.

## Recall check
**Q:** What two parts must every recursive function have?
**A:** A base case that returns directly, and a recursive case that calls itself on a strictly smaller input.

**Q:** What is the space complexity of `factorial(n)` and why?
**A:** O(n): there are n pending calls on the stack at the deepest point.

**Q:** What happens if you forget the base case?
**A:** The calls never stop, the stack fills, and Python raises `RecursionError`.

**Q:** Why is naive recursive Fibonacci exponential?
**A:** Each call spawns two more, recomputing the same sub-problems repeatedly, so the number of calls roughly doubles with each increase in n.
