# Navbar search: eval set

Issue [#273](https://github.com/saayam-for-all/ai/issues/273) maps what a person
types in the navbar search box onto a help category with a synonyms file, no AI.
This set is how we know that file works: 303 real searches in the twelve languages
the web app turns on in test and dev, each with the role typing it and the help category it should
land on.

**A case passes when the first-ranked category from `to_help_categories(query)`
is in its `top_category` list.** The pass bar itself is not decided yet (see
[Open questions](#open-questions)).

Rules come from the Saayam Search Design doc (Nov 19, 2026) and the issue. Category
IDs come from `utils/predict_category_list.py`, the list the classifier and the AI
fallback already use, so a synonyms answer and a fallback answer speak the same IDs.

## Layout

```
docs/metrics/navbar_search_eval/
├── README.md          this file
├── meta.json          what every case shares: roles, traits, ID formats,
│                      length limits, languages and their review status
└── cases/
    ├── en.json        142 cases, the full set
    ├── es.json        one file per language, so a native speaker
    ├── fr.json        reviews exactly one file
    └── ...            (de, pt, ru, hi, bn, te, zh, ar, ur)
```

`tests/test_navbar_search_eval_set.py` checks the set itself. It needs no model,
network or database:

```bash
python -m pytest tests/test_navbar_search_eval_set.py
```

## A case

```json
{
  "id": "ben-sink-leaking",
  "role": "beneficiary",
  "query": "kitchen sink is leaking",
  "language": "en",
  "traits": ["paraphrase"],
  "expected": {
    "top_category": ["3.3.1"],
    "crisis_card": false,
    "question": false,
    "id_token": null,
    "rejected": null
  }
}
```

| Field | Meaning |
| :--- | :--- |
| `id` | Role prefix (`ben`, `vol`, `ste`, `adm`, `sa`), then language for non-English, then a slug. |
| `role` | One of the five dashboard roles. The category a query lands on does not depend on the role; the role makes the query realistic and feeds the one-account-per-role check in the issue's Done-when. |
| `language` | The file's language code. `hi-Latn`, `bn-Latn` and `te-Latn` mark a language typed in English letters. |
| `top_category` | Acceptable IDs for the first-ranked category. One ID unless the taxonomy genuinely overlaps, then every right answer (trait `ambiguous`). `[]`: no category should match. `null`: not scored (crisis, a full ID, or a query the length check rejects). |
| `crisis_card` | The Emergency Contacts card must be on top. |
| `question` | Ends with `?`, or for English starts with how, what, where, who, when, why, which, is or are. |
| `id_token` | `request_id`, `sid`, `partial_id` or `null`, per whitespace token of the cleaned text. A token of 4+ digits is a partial ID, as the design states. |
| `rejected` | `"length"` when the cleaned text is outside 2 to 200 characters. |
| `note` | Why the label is what it is, where a reviewer would otherwise ask. Required on collisions, compounds, regional and script variants. |

Every trait is defined in `meta.json`.

## The set

| Language | Cases | Native review |
| :--- | ---: | :--- |
| English (`en`) | 142 | not required |
| Hindi (`hi`) | 18 | pending |
| Spanish (`es`) | 17 | pending |
| German (`de`) | 16 | pending |
| French (`fr`) | 14 | pending |
| Portuguese (`pt`) | 14 | pending |
| Bengali (`bn`) | 13 | pending |
| Russian (`ru`) | 13 | pending |
| Telugu (`te`) | 13 | pending |
| Mandarin Chinese (`zh`) | 13 | pending |
| **Total** | **273** | |

By role: Beneficiary 212, Volunteer 50, Steward 21, Admin 11, Super Admin 9.

**English** covers every one of the 69 leaf categories and all five roles, with
19 typos, 9 collisions where a shared word could pull the wrong category
("roof is leaking" against Plumbing), 18 ambiguous cases, 10 crisis cases and 3
crisis lookalikes, questions, full and partial IDs, the length limits and
searches that should match nothing.

**Every other language** carries the same 12 core searches with the same answers,
so a score can be compared language by language: donate clothes (2.1), free food
(1.1), grocery delivery (1.2), plumber (3.3.1), rental (3.5), math tutoring
(4.3.1), English classes (4.3.2), doctor (5.1 or 5.1.1), medicine delivery (5.2),
an elderly relative's phone (6.2), a ride to hospital (6.6 or 6.5), and one crisis
phrase. On top of those, each language has the cases that break its own
spelling:

- **Missing accents:** `clases de matematicas`, `livraison de medicaments`, `Moebel verkaufen`
- **Typed in English letters:** `kapde donate karna hai`, `mujhe marna hai`, `kiraye par makan chahiye`, `doctor dekhate chai`, `illu addeki kavali`
- **Script and grammar variants:** traditional Chinese `數學輔導`, Hindi without the nukta, the feminine forms of the Hindi and Urdu crisis phrases
- **The web app's own category names:** Arabic `السباكة` and Urdu `خوراک کی امداد`, from `src/common/i18n/locales/<code>/categories.json`
- **Regional words:** European Portuguese `canalizador` against Brazilian `encanador`; German `Tafel` for a food bank
- **One-word compounds:** `Wasserrohrbruch`
- The issue's own example, `ropa`

Non-English cases were written for this set and are **not ground truth until a
native speaker confirms them.** When one has, set `native_review` to `"done"` and
`reviewer` to their GitHub handle for that language in `meta.json`; the tests
refuse `"done"` without a reviewer.

## What the set already shows the synonyms file must handle

These come from writing the cases, before any synonyms file exists:

- **Chinese has no spaces.** The design's `to_help_categories` splits on spaces,
  so every Chinese query arrives as one token. It needs a segmenter or substring
  matching.
- **German joins words.** `Wasserrohrbruch`, `Englischkurs` and `Arzttermin` each
  hold several terms in one token.
- **French elides.** `d'eau`, `l'évier` and `d'anglais` only match if the tokeniser
  splits on apostrophes.
- **Crisis words are checked before spelling fixes** (design step 3 before step 5),
  so the crisis list itself has to catch misspellings, romanized phrases and both
  grammatical genders.
- **Category 3.6 is spelled `FIND_ROOMATE`** in the code, so "roommate" and
  "roomate" both have to land on it.

## Checked against code under review

All 273 cases agree with:

- `normalize_query` in [#297](https://github.com/saayam-for-all/ai/pull/297): every
  `rejected` label, including `"  a  "` (one character once cleaned) and the 200 and
  201 character cases.
- `classify_token` in [#298](https://github.com/saayam-for-all/ai/pull/298): every
  `id_token` label, including the lowercase Request ID and bare numbers such as
  `2000` and `27606`.

## Open questions

Settled with Mustakim on the issue (Dec 9, 2026):

- **Which category list:** `utils/predict_category_list.py`. Its 80 IDs and names
  match the help categories table requests are saved with. `utils/categories.py` is
  older and nothing new is built on it. Import `help_categories` rather than reading
  either file; since #240 it reads `config/category_with_desc.json` on test and dev.
- **Ten languages or twelve:** twelve, the ones the web app turns on in test and dev:
  the ten above plus Arabic and Urdu. Each language's category names are in the web
  app at `src/common/i18n/locales/<code>/categories.json`.
- **Crisis review:** every crisis case carries the `crisis` trait so the set can be
  reviewed as one group. Mustakim is lining up the reviewer and a native speaker per
  language before launch; `crisis_review` and `native_review` in `meta.json` track it.

Still open:

1. **Bare numbers as partial IDs.** By the design's rule, the `2000` in "need 2000
   dollars for rent" and a ZIP code are partial IDs, and #298 implements it that way.
   The set follows it; product may want otherwise.
2. **Question words**, in English and in the other eleven languages. The design leaves
   `QUESTION_WORDS` open.
3. **The pass bar.** For example, 100% of crisis cases and a set percentage of
   category cases.

## Adding to the set

- A case: add it to its language file. Give it an `id` that follows the pattern, a
  `note` if a reviewer would ask why, and run the tests.
- A language: add `cases/<code>.json` with the 12 core searches, list it under
  `languages` in `meta.json` with `native_review: "pending"`, and add its code to
  `LANGUAGES` in the test.
