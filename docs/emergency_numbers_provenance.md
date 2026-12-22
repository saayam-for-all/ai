# Provenance for `services/emergency_numbers.json`

Emergency numbers are dialled by people in crisis, so every value in the
directory has to be traceable to an official source and verified by a person
before it is committed. This file records where the values changed for
[issue #146](https://github.com/saayam-for-all/ai/issues/146) came from, and
the rules that govern future changes.

## Rules

1. **A number is added only from an official source** — a government or
   national emergency-service page, or an ITU/EENA published list. Not a blog,
   not a travel site, and never a language model's unaided recall.
2. **A language model may research, but never decide.** Using a web-grounded
   model to *find* a candidate number and its citation is fine and is the
   intended way to close the remaining gaps. The citation is then opened and
   read by a person, and it is that person's verification that justifies the
   commit. No number reaches a user because a model produced it.
3. **Never at request time.** The resolver does not call a model. A generated
   number looks authoritative and would be dialled; a wrong one is a larger
   liability than showing "unavailable". Resolution must also be deterministic
   and instant, and model calls in this codebase are neither — category
   prediction takes seven to thirteen seconds and returns different results for
   identical inputs.
4. **Nothing crosses a border.** A number may only appear under the country it
   belongs to. `test_emergency_dataset.py` and `test_emergency_locale.py`
   enforce this on every build.

## Changes made for issue #146

### Corrections to existing values

| Country | Field | Was | Now | Why |
| --- | --- | --- | --- | --- |
| AU | `police`, `ambulance`, `fire` | `"0"` | `"000"` | Australia's emergency number is Triple Zero, `000`. The stored value had lost its leading zeros, which is what happens when a number is round-tripped through a spreadsheet as an integer. `"0"` is not dialable and no country uses it. Source: Australian Government, Triple Zero (000) service. |
| PK | `ambulance` | `"115 and 1122"` | `"1122"` | The stored value was prose, not a number: a click-to-call link built from it cannot connect. `1122` is Rescue 1122, Pakistan's government emergency ambulance and rescue service. `115` is the Edhi Foundation ambulance, a charity line; the government service is the correct primary. Source: Punjab Emergency Service (Rescue 1122). |

### Services added for India

Issue #146 names these routes explicitly. India already had `police` (112),
`ambulance` (108) and `fire` (101) on record.

| Field | Value | Notes |
| --- | --- | --- |
| `general_emergency` | `112` | The pan-India single emergency number (ERSS 112), Ministry of Home Affairs. |
| `disaster_management` | `108` | Emergency Response Service, used for medical, police and fire/disaster response across most states. |
| `women_helpline` | `1091` | National Women Helpline, Ministry of Women and Child Development. |

`ambulance` was left at `108` rather than changed to the `102` named in the
issue. Both are real. `108` is the pan-India emergency ambulance and is the
number to dial in an emergency; `102` is the free maternal and child health
ambulance and is not the general emergency route. `108` was already in the
directory and verified, so it stays.

`suicide_helpline` was left at the existing `9152987821`. It is not a US
number and satisfies the issue. It is worth a separate review: Tele-MANAS
(`14416`), the Government of India's national mental-health helpline, is
toll-free, twenty-four hour and multilingual, and is likely the better primary.
That change is deliberately **not** bundled here — replacing a working verified
number is its own reviewed change, not a side effect of a safety fix.

### `general_emergency` added

The field names a country's own pan-emergency line and is what the resolver
falls back to when a specific service is missing for that country. It was added
only where the number is well established, and only where stating it explicitly
changes or clarifies the outcome. Countries not listed here fall back to their
own `police` number, which for most of the directory *is* the national single
number.

| Country | `general_emergency` | Note |
| --- | --- | --- |
| AU | `000` | Triple Zero. |
| BE | `112` | Police is `101`; `112` is the single European emergency number. |
| CA | `911` | Same as police; stated explicitly. |
| CH | `112` | Police is `117`. |
| DE | `112` | Police is `110`. |
| GB | `999` | `112` also connects. |
| GR | `112` | Police is `100`. |
| IN | `112` | ERSS, the pan-India number. |
| NZ | `111` | Same as police; stated explicitly. |
| PL | `112` | Police is `997`. |
| RS | `112` | Police is `192`. |
| RU | `112` | Police is `102`. |
| SK | `112` | Police is `158`. |
| UA | `112` | Police is `102`. |
| US | `911` | Same as police; stated explicitly. |

`112` is the single emergency number across the EU and EEA by law
(Directive 2002/22/EC, Article 26), which is the basis for every `112` above.

## Directory replaced by the S3 dataset (issue #334)

The data team designated `s3://saayam-virginia-public/emergency_contact.json`
as the ground truth, and `services/emergency_numbers.json` is now a
byte-identical copy of it: MD5 `712452bd2f3db75e71c7300959b61f69` (the S3
ETag), SHA-256
`0ed2ea18cf60fcab25a027f33b73d20943d7302bb7de96439e915ea788b750fb`. The
bundled file is only the fallback for when S3 cannot be read, and keeping the
two identical means a fallback never changes what a person is told.

This is the data team's final version (October 2026). A first version
(September 29, MD5 `7dd6a882…`) differed in five places that review on PR #202
flagged; the data team corrected them in this one: PK `ambulance` back to
`1122`, GB `general_emergency` back to `999` (with `112` as
`general_emergency_alternate`), TR `police` `155`, UA `general_emergency`
`112`, and CO `general_emergency` `123`.

Coverage grows from 73 countries to 249. Compared with the directory the
sections above describe, the S3 dataset changes the following. Rule 1
applies: these values came from the data team's dataset, not from a
per-number official source recorded here, so each is a candidate for review.

**Changes a documented `general_emergency`**

| Country | Was | Now | Effect |
| --- | --- | --- | --- |
| CH | `112` | absent | The general line and every fallback resolve to police, `117`. Confirmed as intended by the data team (October 2026). |

**Adds an alternate general line**

| Country | `general_emergency` | `general_emergency_alternate` |
| --- | --- | --- |
| GB | `999` (unchanged) | `112` (new) |

**Replaces other stored numbers**

| Country | Changed fields |
| --- | --- |
| BG | police `112`→`166`, ambulance `112`→`150`, fire `112`→`160` |
| CO | police `123`→`112`, ambulance `123`→`125`, fire `123`→`119` (`123` kept as `general_emergency`) |
| CZ | police `112`→`158`, ambulance `112`→`155`, fire `112`→`150` |
| EG | police `112`→`122` |
| FR | police `112`→`17`, ambulance `112`→`15`, fire `112`→`18` |
| HR | police `112`→`192`, ambulance `112`→`194`, fire `112`→`193` |
| HU | police `112`→`107`, ambulance `112`→`104`, fire `112`→`105` |
| TR | police `112`→`155` |
| UZ | ambulance `101`→`103`, fire `103`→`101` (a correction: they were swapped) |
| VE | police, ambulance, fire `911`→`171` (`911` kept as `general_emergency`) |
| ZA | spaces removed: `10 111`→`10111`, `10 177`→`10177` |

Where a specific line replaced `112`, the country gained `general_emergency`
`112`, so the general route is unchanged for BG, CZ, EG, FR, HR, HU and TR.

**Removes regional overrides.** The previous directory had all 50 US states
and three Indian states. The S3 dataset has regional entries only for
Karnataka (Bengaluru, Mysuru, ZIP 560001). Every removed entry repeated its
country's numbers, so lookups return the same numbers, reported at
`match_level` `country` instead of `state` or `city`.

## Official sources by country (issue #257)

Every value here was checked against the dataset at MD5
`712452bd2f3db75e71c7300959b61f69`. "Read by" is the person who opened the
source and read it; "Second reader" is the person who opened it again
independently. A value whose source disagrees with the dataset is recorded
here and changed only in its own pull request, after both readers agree.
"No official source found" is recorded as such, never filled with a guess.

### United States (launch country)

| Service | Dataset value | Official source | Matches | Read on | Read by | Second reader |
| --- | --- | --- | --- | --- | --- | --- |
| `general_emergency` | `911` | National 911 Program (NHTSA, U.S. Department of Transportation), https://www.911.gov/about | yes | 2026-12-08 | @Nesh1306 | @Atharva2223 (2026-12-16) |
| `police` | `911` | Same source as `general_emergency`. | yes | 2026-12-08 | @Nesh1306 | @Atharva2223 (2026-12-16) |
| `ambulance` | `911` | Same source as `general_emergency`. | yes | 2026-12-08 | @Nesh1306 | @Atharva2223 (2026-12-16) |
| `fire` | `911` | Same source as `general_emergency`. | yes | 2026-12-08 | @Nesh1306 | @Atharva2223 (2026-12-16) |
| `suicide_helpline` | `988` | 988 Suicide & Crisis Lifeline, SAMHSA (U.S. Department of Health and Human Services), https://www.samhsa.gov/mental-health/988 | yes | 2026-12-08 | @Nesh1306 | @Atharva2223 (2026-12-16) |

The 911.gov page states that 911 is the universal number to reach police, fire
or emergency medical assistance. The SAMHSA page states "Text, call, or chat 988".
SAMHSA moved the 988 page from `/988` to `/mental-health/988`; the second read
was made on the new address, and both readers confirmed it there.
The US has no state or city entries in the dataset, so there is nothing
sub-national to source.

### India (IN) - source research and pending human review

The following **17 existing entries** are transcribed from the dataset: eight
national default services and nine entries for Karnataka, Bengaluru, Mysuru,
and ZIP `560001`. **These are not completed verifications.** The URLs are
candidate sources found through research, not evidence of a reading by
@Atharva2223. Human-review fields remain pending until a person opens each
relevant source, confirms the number **and geographic/service scope**, and
records their actual reading date. The **Assigned first reviewer** column
names the person responsible for checking each source; it is **not**
a claim that the source has already been read or verified.

Every India source requires an independent second reading by @Nesh1306, even
where both readers agree. Where no eligible official source is established,
research must continue; do not mark "No official source found" merely because
initial research was inconclusive.

#### India - national default entries

| Service | Dataset value | Official-source candidate (not yet human verified) | Matches | Read on | Assigned first reviewer | Second reader |
| --- | --- | --- | --- | --- | --- | --- |
| `general_emergency` | `112` | National Portal of India, https://www.india.gov.in/directory/helpline | Pending | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| `police` | `112` | National Portal of India, https://www.india.gov.in/directory/helpline (ERSS police dispatch) | Pending | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| `ambulance` | `108` | National Health Mission, https://nhm.gov.in/nrhm-components/index1.php?lang=1&level=2&lid=189&sublinkid=1217 | Pending; check nationwide coverage | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| `fire` | `101` | National Portal of India, https://www.india.gov.in/directory/helpline | Pending | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| `disaster_management` | `108` | Government of India tourism emergency directory, https://www.incredibleindia.gov.in/en/emergency | Pending; verify service classification | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| `women_helpline` | `1091` | Government of India tourism emergency directory, https://www.incredibleindia.gov.in/en/emergency | Pending; compare national WCD `181` | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| `suicide_helpline` | `9152987821` | No eligible official source established by preliminary research; investigate iCALL and source eligibility | Pending; source not established | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| `child_helpline` | `1098` | Ministry of Women and Child Development, https://www.wcd.gov.in/child/child-helpline | Pending | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |

#### India - Karnataka state and existing local overrides

| Location | Service | Dataset value | Official-source candidate (not yet human verified) | Matches | Read on | Assigned first reviewer | Second reader |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Karnataka | `police` | `112` | National Portal of India, https://www.india.gov.in/directory/helpline | Pending; check statewide applicability | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| Karnataka | `ambulance` | `108` | Uttara Kannada district government, https://uttarakannada.nic.in/en/helpline/ | Pending; check statewide applicability | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| Karnataka | `fire` | `101` | Uttara Kannada district government, https://uttarakannada.nic.in/en/helpline/ | Pending; check statewide applicability | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| Bengaluru | `police` | `112` | Bengaluru Urban district government, https://bengaluruurban.nic.in/en/ | Pending | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| Bengaluru | `ambulance` | `108` | National Health Mission, https://nhm.gov.in/nrhm-components/index1.php?lang=1&level=2&lid=189&sublinkid=1217 | Pending; Bengaluru district also lists `102` | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| Mysuru | `police` | `112` | National Portal of India, https://www.india.gov.in/directory/helpline | Pending; Mysuru district also lists `100` | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| Mysuru | `ambulance` | `108` | Mysuru district government, https://mysore.nic.in/en/helpline/ | Pending; district lists `102/108` | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| ZIP `560001` | `police` | `112` | Bengaluru Urban district government, https://bengaluruurban.nic.in/en/ | Pending; confirm ZIP applicability | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |
| ZIP `560001` | `ambulance` | `108` | National Health Mission, https://nhm.gov.in/nrhm-components/index1.php?lang=1&level=2&lid=189&sublinkid=1217 | Pending; confirm ZIP applicability and `102` distinction | 2026-12-15 | @Atharva2223 | @Nesh1306 (pending) |

#### India - questions and potential discrepancies for independent review

- **Women helpline:** The stored `1091` is listed by the Government of India
  tourism emergency directory and by some state/district governments. The
  Ministry of Women and Child Development describes `181` as the universal
  Women Helpline: https://www.wcd.gov.in/public/women/help. Confirm whether
  the recorded service is intended to be the WCD national program, a police
  women-in-distress service, or a regionally scoped hotline. Do not change the
  value without the separate Issue #257 discrepancy process.
- **Ambulance:** NHM documents `108` emergency response and `102` primarily
  for maternal/child transport. The Bengaluru Urban district helpline lists
  `102`, while Mysuru district lists `102/108`. Compare service function and
  geographic coverage before determining whether any entry is wrong:
  https://bengaluruurban.nic.in/en/helpline/ and
  https://mysore.nic.in/en/helpline/.
- **Disaster management:** The Government of India tourism emergency directory
  lists `108` for disaster management, but state disaster-response agencies
  may list separate control-room numbers such as `1070` or `1077`. Check that
  `108` really supports the dataset's specific category and national scope.
- **Suicide helpline:** The dataset stores `9152987821`, associated in past
  project notes with the iCALL counselling service. A qualifying government,
  national emergency-service, ITU, or EENA source for the exact stored value
  has not yet been established. The Government of India's Tele-MANAS service
  publishes `14416` at https://telemanas.mohfw.gov.in/; this does **not** by
  itself disprove the iCALL entry, but it warrants independent scope review.
- **Karnataka overrides:** A national source can support national `112`; a
  source from one Karnataka district does not automatically establish statewide
  coverage. Confirm each override's geographic scope, including ZIP `560001`.

**Review status:** Initial source research only; human first review pending;
human second review pending. No emergency-number data has been changed.

## Known gaps

These are real and are **not** closed by this change. The general-emergency
fallback means users are given a working in-country number rather than nothing,
and never a foreign one, but a dedicated line is better than a general one.

- **`suicide_helpline` is absent for 244 of 249 countries.** Only Austria,
  Australia, Canada, India and the United States have one (as of the S3
  dataset, September 29, 2026). Everywhere else the mental-health row now resolves to
  that country's general emergency line, flagged `is_fallback: true`. Closing
  this properly means researching each country's national line with a citation
  and having a person verify it, per the rules above.
- **`disaster_management` exists for 9 countries and `women_helpline` for 4.**
  Same treatment and same remedy.
- **No drift detection.** Emergency numbers change rarely but they do change,
  and nothing here re-verifies the directory against its sources. A scheduled
  job that re-checks and opens an issue on a discrepancy is the durable fix.
