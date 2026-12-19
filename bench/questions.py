"""Automata accuracy benchmark: questions with automatic grading.

Each item: (id, topic, question, grader). Graders:
  ("num", value, tolerance)     the final answer's number is within tolerance (relative if < 1)
  ("any", [words...])           the final answer contains one of the words (case-insensitive)
  ("all", [words...])           the final answer contains all of the words
  ("code", "function", tests)   the reply's last ```python block defines `function`; tests are asserts
Answers that depend on today's date assume 16 December 2026 (the run checks the date first).
"""

TAIL = "\n\nAnswer directly (no clarifying questions). End with one line: `Answer: <final answer>`."

QUESTIONS = [
    # ---- maths: exact arithmetic --------------------------------------------------
    ("m1", "maths", "What is 7493 × 8617?", ("num", 64567181, 0)),
    ("m2", "maths", "What is 123456789 × 987654321?", ("num", 121932631112635269, 0)),
    ("m3", "maths", "What is 2^64 mod 1000003?", ("num", 350687, 0)),
    ("m4", "maths", "What is 17^23 mod 31?", ("num", 13, 0)),
    ("m5", "maths", "What is the sum of all prime numbers below 1000?", ("num", 76127, 0)),
    ("m6", "maths", "How many trailing zeros does 1000! have?", ("num", 249, 0)),
    ("m7", "maths", "How many distinct arrangements of the letters of MISSISSIPPI are there?", ("num", 34650, 0)),
    ("m8", "maths", "How many days are there from 14 March 2026 to 16 December 2026 (not counting the start day)?",
     ("num", 277, 0)),
    ("m9", "maths", "Evaluate the integral of x^2·e^x from 0 to 1, to 5 decimal places.", ("num", 0.71828, 0.00002)),
    ("m10", "maths", "What is the derivative of x^3·ln(x) at x = e? Give a decimal to 3 places.",
     ("num", 29.556, 0.0005)),
    ("m11", "maths", "What is the sum of k^2 for k = 1 to 100?", ("num", 338350, 0)),
    ("m12", "maths", "What is the probability of at least one six in four rolls of a fair die? Give a decimal to 4 places.",
     ("num", 0.5177, 0.0002)),
    ("m13", "maths", "How many 5-card hands can be dealt from a standard 52-card deck?", ("num", 2598960, 0)),
    ("m14", "maths", "What is gcd(1071, 462)?", ("num", 21, 0)),
    ("m15", "maths", "A shop raises a price by 25% and then cuts the new price by 20%. What is the overall percentage change?",
     ("num", 0, 0)),

    # ---- code: write a function (run against tests) ---------------------------------
    ("c1", "code", "Write a Python function roman_to_int(s) that converts a Roman numeral string to an integer.",
     ("code", "roman_to_int", ["roman_to_int('III')==3", "roman_to_int('MCMXCIV')==1994", "roman_to_int('XLIV')==44"])),
    ("c2", "code", "Write a Python function merge_intervals(intervals) that merges overlapping [start, end] intervals "
                   "and returns them sorted as a list of lists.",
     ("code", "merge_intervals", ["merge_intervals([[1,3],[2,6],[8,10],[15,18]])==[[1,6],[8,10],[15,18]]",
                                  "merge_intervals([[1,4],[4,5]])==[[1,5]]", "merge_intervals([])==[]",
                                  "merge_intervals([[5,7],[1,2]])==[[1,2],[5,7]]"])),
    ("c3", "code", "Write a Python function fib_mod(n) returning the n-th Fibonacci number (fib(0)=0, fib(1)=1) "
                   "modulo 1_000_000_007. It must handle n up to 10**18 quickly.",
     ("code", "fib_mod", ["fib_mod(0)==0", "fib_mod(10)==55", "fib_mod(1000)==517691607",
                          "fib_mod(10**18)==209783453"])),
    ("c4", "code", "Write a Python function is_valid(s) that returns True if a string of brackets ()[]{} is balanced.",
     ("code", "is_valid", ["is_valid('()[]{}')", "not is_valid('(]')", "is_valid('{[]}')", "not is_valid('((')",
                           "is_valid('')"])),
    ("c5", "code", "Write a Python function lcs_len(a, b) returning the length of the longest common subsequence of two strings.",
     ("code", "lcs_len", ["lcs_len('abcde','ace')==3", "lcs_len('abc','def')==0", "lcs_len('AGGTAB','GXTXAYB')==4"])),
    ("c6", "code", "Write a Python function count_islands(grid) where grid is a list of strings of '1' (land) and '0' "
                   "(water); count 4-directionally connected islands.",
     ("code", "count_islands", ["count_islands(['11000','11000','00100','00011'])==3", "count_islands([])==0",
                                "count_islands(['111','010','111'])==1"])),

    # ---- code: predict the output --------------------------------------------------
    ("c7", "code", "What does this Python print?\n```python\ndef f(x, acc=[]):\n    acc.append(x)\n    return acc\n"
                   "f(1)\nprint(f(2))\n```", ("any", ["[1, 2]"])),
    ("c8", "code", "What does this Python print?\n```python\nprint(round(2.5), round(3.5), 0.1 + 0.2 == 0.3)\n```",
     ("all", ["2", "4", "false"])),
    ("c9", "code", "What does this JavaScript log?\n```js\nconsole.log([10, 9, 1].sort())\n```",
     ("any", ["[1, 10, 9]", "[ 1, 10, 9 ]", "1, 10, 9", "1,10,9"])),
    ("c10", "code", "In Python, what is the value of `len({1, 1.0, True})`?", ("num", 1, 0)),

    # ---- facts -----------------------------------------------------------------------
    ("f1", "facts", "What is the atomic number of hafnium?", ("num", 72, 0)),
    ("f2", "facts", "In what year was the Peace of Westphalia signed?", ("num", 1648, 0)),
    ("f3", "facts", "What is the exact speed of light in vacuum in metres per second?", ("num", 299792458, 0)),
    ("f4", "facts", "Who wrote the novel 'The Master and Margarita'?", ("any", ["bulgakov"])),
    ("f5", "facts", "What is the chemical symbol for tungsten?", ("any", ["W"])),
    ("f6", "facts", "Which planet has the most confirmed moons as of 2025?", ("any", ["saturn"])),

    # ---- current events and the date (needs the date or search) ------------------------
    ("n1", "current", "What day of the week is it today?", ("any", ["wednesday"])),
    ("n2", "current", "Who won the 2026 World Chess Championship match?", ("any", ["sindarov"])),
    ("n3", "current", "Which player won the 2026 Candidates Tournament (open section)?", ("any", ["sindarov"])),

    # ---- esoteric: astrology, tarot, numerology, I Ching -----------------------------
    ("e1", "esoteric", "In traditional (pre-modern) astrology, which planet rules Scorpio?", ("any", ["mars"])),
    ("e2", "esoteric", "In modern Western astrology, which planet rules Aquarius?", ("any", ["uranus"])),
    ("e3", "esoteric", "In which zodiac sign is the Sun exalted?", ("any", ["aries"])),
    ("e4", "esoteric", "What is the tropical Sun sign of someone born on 3 August 1990?", ("any", ["leo"])),
    ("e5", "esoteric", "What is the modality (quality) of Virgo: cardinal, fixed or mutable?", ("any", ["mutable"])),
    ("e6", "esoteric", "Which astrological house is traditionally associated with marriage and partnerships?",
     ("any", ["7", "7th", "seventh"])),
    ("e7", "esoteric", "Which Major Arcana tarot card is numbered XIII?", ("any", ["death"])),
    ("e8", "esoteric", "How many cards are in a standard tarot deck?", ("num", 78, 0)),
    ("e9", "esoteric", "How many hexagrams are in the I Ching?", ("num", 64, 0)),
    ("e10", "esoteric", "Using the common Pythagorean method (add all digits, reduce to one digit, keeping master "
                        "numbers 11, 22, 33), what is the life path number for the birth date 3 August 1990?",
     ("num", 3, 0)),
    ("e11", "esoteric", "Which animal of the Chinese zodiac is associated with the year 2026?", ("any", ["horse"])),
    ("e12", "esoteric", "In the Caro-Kann Defence, Advance Variation (1.e4 c6 2.d4 d5 3.e5), what is Black's most "
                        "common third move? Give it in algebraic notation.", ("any", ["bf5"])),

    # ---- reasoning traps -------------------------------------------------------------
    ("r1", "reasoning", "How many times does the letter r appear in the word 'strawberry'?", ("num", 3, 0)),
    ("r2", "reasoning", "Which is larger: 9.11 or 9.9?", ("num", 9.9, 0)),
    ("r3", "reasoning", "Alice has 3 brothers and 2 sisters. How many sisters does one of Alice's brothers have?",
     ("num", 3, 0)),
    ("r4", "reasoning", "How many times does the letter e appear in 'nevertheless'?", ("num", 4, 0)),
    ("r5", "reasoning", "A bat and a ball cost $1.10 in total. The bat costs $1.00 more than the ball. How many cents "
                        "does the ball cost?", ("num", 5, 0)),
    ("r6", "reasoning", "If it takes 5 machines 5 minutes to make 5 widgets, how many minutes would it take 100 "
                        "machines to make 100 widgets?", ("num", 5, 0)),
]

# A harder tier: the model gets the first tier almost entirely right, so differences
# only show on exact computation, traps, obscure conventions and events after training.
HARD = [
    ("hm1", "maths", "What is 3^200 mod 1000000007?", ("num", 136318165, 0)),
    ("hm2", "maths", "How many primes are there below one million?", ("num", 78498, 0)),
    ("hm3", "maths", "What is the 10,001st prime number?", ("num", 104743, 0)),
    ("hm4", "maths", "What is the sum of the decimal digits of 2^1234?", ("num", 1636, 0)),
    ("hm5", "maths", "What is the binomial coefficient C(37, 13)?", ("num", 3562467300, 0)),
    ("hm6", "maths", "What is the determinant of the matrix [[2,-1,3,4],[0,5,-2,1],[3,1,0,-2],[1,2,4,3]]?",
     ("num", 280, 0)),
    ("hm7", "maths", "Find the real root of x^3 - 6x^2 + 11x - 6.5 = 0 to 4 decimal places.", ("num", 3.1915, 0.00006)),
    ("hm8", "maths", "What is the expected number of rolls of a fair die until you get two sixes in a row?",
     ("num", 42, 0)),
    ("hm9", "maths", "In a group of 23 people (365 equally likely birthdays, no leap years), what is the probability "
                     "that at least two share a birthday? Give 4 decimal places.", ("num", 0.5073, 0.00006)),
    ("hm10", "maths", "What is 1/7 + 1/11 + 1/13 as a fraction in lowest terms?", ("any", ["311/1001"])),
    ("hm11", "maths", "How many days are there from 1 January 1900 to 16 December 2026?", ("num", 46370, 0)),
    ("hm12", "maths", "On what day of the week was 4 July 1776?", ("any", ["thursday"])),
    ("hm13", "maths", "What is the angle in degrees between the hour and minute hands of a clock at 3:15?",
     ("num", 7.5, 0)),

    ("hc1", "code", "Write a Python function int_to_roman(n) for 1 <= n <= 3999.",
     ("code", "int_to_roman", ["int_to_roman(3999)=='MMMCMXCIX'", "int_to_roman(4)=='IV'", "int_to_roman(1994)=='MCMXCIV'",
                               "int_to_roman(40)=='XL'"])),
    ("hc2", "code", "Write a Python function edit_distance(a, b) returning the Levenshtein distance.",
     ("code", "edit_distance", ["edit_distance('kitten','sitting')==3", "edit_distance('','abc')==3",
                                "edit_distance('intention','execution')==5", "edit_distance('same','same')==0"])),
    ("hc3", "code", "Write a Python function parse_duration(s) that turns strings like '1h30m15s', '45s', '2h' or "
                    "'1h5s' into a number of seconds.",
     ("code", "parse_duration", ["parse_duration('1h30m15s')==5415", "parse_duration('45s')==45",
                                 "parse_duration('2h')==7200", "parse_duration('1h5s')==3605"])),
    ("hc4", "code", "Write a Python function eval_rpn(tokens) that evaluates Reverse Polish Notation with + - * / on "
                    "integers, where division truncates toward zero.",
     ("code", "eval_rpn", ["eval_rpn(['2','1','+','3','*'])==9", "eval_rpn(['4','13','5','/','+'])==6",
                           "eval_rpn(['10','6','9','3','+','-11','*','/','*','17','+','5','+'])==22",
                           "eval_rpn(['7','-3','/'])==-2"])),
    ("hc5", "code", "Write a Python function next_permutation(lst) that returns (as a new list) the next "
                    "lexicographic permutation, wrapping around to the sorted order after the last one.",
     ("code", "next_permutation", ["next_permutation([1,2,3])==[1,3,2]", "next_permutation([3,2,1])==[1,2,3]",
                                   "next_permutation([1,1,5])==[1,5,1]", "next_permutation([1,3,2])==[2,1,3]"])),
    ("hc6", "code", "Write a Python function kth_smallest(matrix, k) for an n×n matrix whose rows and columns are "
                    "sorted ascending; k is 1-based.",
     ("code", "kth_smallest", ["kth_smallest([[1,5,9],[10,11,13],[12,13,15]],8)==13", "kth_smallest([[-5]],1)==-5",
                               "kth_smallest([[1,2],[1,3]],2)==1"])),
    ("hc7", "code", "What does this Python print?\n```python\na = [[0] * 3] * 3\na[0][0] = 1\nprint(a)\n```",
     ("any", ["[[1, 0, 0], [1, 0, 0], [1, 0, 0]]"])),
    ("hc8", "code", "What does this JavaScript log?\n```js\nconsole.log(['1', '2', '3'].map(parseInt))\n```",
     ("all", ["1", "nan"])),
    ("hc9", "code", "What does this Python print?\n```python\nprint(int('0b101', 0) + int('0o17', 0))\n```",
     ("num", 20, 0)),
    ("hc10", "code", "What does this JavaScript log?\n```js\nconsole.log(0.1 * 3, [] + {}, typeof NaN)\n```",
     ("all", ["0.30000000000000004", "[object object]", "number"])),

    ("hf1", "facts", "In what year was the Battle of Plassey fought?", ("num", 1757, 0)),
    ("hf2", "facts", "Who composed the opera 'Rusalka' (1901)?", ("any", ["dvořák", "dvorak", "dvorák"])),
    ("hf3", "facts", "What is the SI prefix for 10^-21?", ("any", ["zepto"])),
    ("hf4", "facts", "What is the melting point of gallium in degrees Celsius, to one decimal place?",
     ("num", 29.8, 0.05)),
    ("hf5", "facts", "Who painted 'The Garden of Earthly Delights'?", ("any", ["bosch"])),

    ("hn1", "current", "Which country won the 2026 FIFA World Cup?", ("any", ["spain"])),
    ("hn2", "current", "Who won the 2026 Nobel Prize in Literature?", ("any", ["anne carson", "carson"])),
    ("hn3", "current", "What date will it be 100 days from today?", ("all", ["26", "march", "2027"])),

    ("he1", "esoteric", "In which sign is Mars in its fall?", ("any", ["cancer"])),
    ("he2", "esoteric", "Which planet is in its fall in Libra?", ("any", ["sun"])),
    ("he3", "esoteric", "Which two signs does Saturn rule in traditional astrology?", ("all", ["capricorn", "aquarius"])),
    ("he4", "esoteric", "In which sign is Jupiter exalted?", ("any", ["cancer"])),
    ("he5", "esoteric", "In which sign is the Moon in its detriment?", ("any", ["capricorn"])),
    ("he6", "esoteric", "In the Rider–Waite–Smith tarot, which number does the Strength card carry?",
     ("any", ["viii", "8"])),
    ("he7", "esoteric", "What is the name or meaning of the 64th hexagram of the I Ching (King Wen sequence)?",
     ("any", ["wei ji", "before completion", "not yet", "weiji"])),
    ("he8", "esoteric", "How many nakshatras are used in Vedic astrology's standard system?", ("num", 27, 0)),
    ("he9", "esoteric", "Which nakshatra is the first in the standard Vedic list?", ("any", ["ashwini", "ashvini", "aswini"])),
    ("he10", "esoteric", "Using the sidereal zodiac with the Lahiri ayanamsa, what is the Sun sign of someone born "
                         "on 3 August 1990?", ("any", ["cancer", "karka", "karkata"])),
    ("he11", "esoteric", "Which Chinese zodiac animal applies to someone born on 20 January 1990?",
     ("any", ["snake"])),
    ("he12", "esoteric", "In Chaldean numerology, which single digit is never assigned to any letter?",
     ("num", 9, 0)),
    ("he13", "esoteric", "In which tropical zodiac sign was the Moon at 12:00 UTC on 1 January 2000?",
     ("any", ["scorpio"])),

    ("hr1", "reasoning", "How many times does the letter s appear in \"Mississippi's assistants\"?", ("num", 9, 0)),
    ("hr2", "reasoning", "Spell the word 'lollipop' backwards.", ("any", ["popillol"])),
    ("hr3", "reasoning", "Which weighs more: a kilogram of feathers or a pound of steel?",
     ("any", ["feathers", "kilogram of feathers"])),
    ("hr4", "reasoning", "I have 10 apples. I eat 2 bananas and give away 3 oranges. How many apples do I have?",
     ("num", 10, 0)),
]
QUESTIONS += HARD
