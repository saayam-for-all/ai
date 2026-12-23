"""
Fill in each answer, then run:  python onboarding_check.py

Short answers are fine. The point is that you looked, not that you memorised.
"""

# --- Mission 2: reading the code -------------------------------------------

# Which file defines the category taxonomy the classifier chooses from?
# Give the path relative to the repo root, e.g. "utils/example.py"
TAXONOMY_FILE = "utils/categories.py"

# How many TOP LEVEL categories are there? (an integer)
# Hint: utils/predict_category_list.py has a helper that returns them.
TOP_LEVEL_COUNT = 7

# What is the name of the function in lambda_function.py that handles
# category prediction requests?
PREDICT_HANDLER = "predict_category_handler"


# --- Mission 2.5: the architecture ------------------------------------------

# lambda_function.py has a unified router, lambda_handler, which picks a service
# out of the request and calls that service's handler. How many services can it
# dispatch to? (an integer). ARCHITECTURE_MAP.md draws this.
ROUTER_SERVICE_COUNT = 7

# Name one CONTRACT test from tests/ that you read. The test function name is
# enough, e.g. "test_something"; a full "tests/test_file.py::test_something"
# also works. docs/testing/TEST_CATALOGUE.md says which files are contract
# tests.
CONTRACT_TEST = "test_response_body_stays_an_object"

# In your own words: what behaviour does that test protect, and what would
# break for the web client if it started failing?
CONTRACT_TEST_PROTECTS = ("The response body must stay a JSON object, not a string. If this fails, the web "
                          "client reads response.body.categories, subject and answer as undefined, so "
                          "category prediction and subject generation look broken.")


# --- Mission 3: the incident ------------------------------------------------

# In one sentence: why did a single upstream change break several services
# at once?
INCIDENT_ROOT_CAUSE = ("Groq retired the Llama models that our code had hardcoded in several places, "
                       "so every service calling them failed at once.")

# Name ONE change that would have reduced the impact.
INCIDENT_PREVENTION = ("When the model fails, still accept the request but mark it unsorted, "
                       "and alert the devs.")


# --- Mission 4: tools -------------------------------------------------------

# You measured the tool path against asking the model directly. For a lookup
# over 73 fixed rows, does a model belong in the request path at all? Say what
# you measured and what you concluded. Disagreeing with the README is fine if
# you show your numbers.
TOOL_VS_DIRECT = ("I measured 5 questions. The tool path used about 899 tokens and 4.3s per question; "
                  "asking directly used about 180 tokens and 2.8s (Groq timing was noisy). The tool made "
                  "answers correct and refusable, but a model is not needed to look up a fixed row. "
                  "Use it only to turn free text into country and service, then answer from code.")


# --- Mission 6: grounding (elective) ----------------------------------------

# Your grounded search returns fewer organizations than the current one, and
# some queries return none. Explain that to somebody who wanted six results.
GROUNDING_TRADEOFF = ""


# --- Mission 5: evaluation --------------------------------------------------

# Which metric did you choose, and what does it fail to capture? Every metric
# is wrong about something; name yours.
EVAL_METRIC = ("A rule-based score per case: at most 70 characters, clean format, stated details kept "
               "(keyword groups), no invented severity or diagnosis words, no status filler, and no-request "
               "inputs must give General Inquiry or nothing. It misses how well the subject reads and any "
               "invented detail not on my word list, and keywords are blunt: 'Insomnia' lost a point for 'sleep'.")


# --- Your own observations and feedback -------------------------------------

# Run a few descriptions through the harness. Write 3+ sentences on something
# that surprised you, confused you, or looked wrong.
OBSERVATIONS = ("'I need help with my car' behaved badly. In the sandbox it returned Rental (renting a home) "
                "4 times out of 5 and an empty list once. On dev, 'car help' was filed under Housing repair at "
                "0.95 confidence, while 'my car broke down and I cannot afford the repair' correctly gave General. "
                "The same sentence gave different answers on different runs, so one run proves nothing. In the "
                "prompt evals, the subject prompt copied no-request inputs like 'Hello' back as the subject, and a "
                "rule I added to fix that made other outputs slightly worse. The common thread: a failed or empty "
                "model result looks like a real answer unless the code says otherwise.")

# Something in this onboarding that was unclear, broken, or could be better.
# Genuinely useful to us. "Nothing" is a valid answer only if you mean it.
FEEDBACK = ("onboarding_check.py fails on dev with AttributeError _use_groq because utils/client.py changed "
            "in #237, so I used a local wrapper that supplies the key. The check accepts only utils/categories.py "
            "as the taxonomy file, but the classifier reads config/category_with_desc.json. The README says 73 "
            "rows for the emergency data, but the file has 249 countries. The free Groq tier allows only 100 "
            "requests a day per model, which ran out during Missions 4 and 5, and the README does not warn about "
            "it. The pip error on Python 3.9 is confusing even though the README says 3.11. The CAPA entry for the "
            "August outage has no root cause filled in, so Mission 3 cannot be compared with it.")
