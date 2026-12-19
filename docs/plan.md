# The plan

**Sitôt**. In French, *sitôt dit, sitôt fait* means "no sooner said than done": the customer says it, and the visit, the part and the invoice follow.

**From breakdown to payment with no phone calls and no paper: the right technician, with the right part.**

The case is in [understanding-brevane.md](understanding-brevane.md). The measurements quoted here are in [evidence.md](evidence.md) and [figures.md](figures.md).

## 1. The problem we solve

One breakdown crosses three people, and information is lost at each step.

| Where | What happens today | Size |
|---|---|---|
| Customer → office | They phone, or phone again to ask when the technician is coming | 15% of calls missed, 33% on Mondays from 8 to 10 am |
| Office → technician | Assigned by eye, with no hint of which part will be needed | 4,031 breakdowns a year stopped by a missing part |
| Technician → office | Paper in Lyon, free text in Paris | €131k of visits never billed, €72k of Lyon parts not charged |
| Invoice → payment | One person chases both sites, one invoice at a time | 2,081 overdue visit invoices on 1 December, €570k; 42% never chased |

We solve this one journey from start to end. We do not touch quotes, contract renewals or the debt from installations.

## 2. What we build

One web app with three screens and no login. A switch at the top changes between them.

**Screens are in French**, the language of the people who use them, with an English switch for the jury.

```mermaid
flowchart TD
  C["CUSTOMER<br>picks the machine, says what fails,<br>picks when we can come"] --> S["Code finds the fault code,<br>the contract and the likely parts"]
  S --> O["OFFICE<br>sees the recommended technician<br>and confirms"]
  O --> T["TECHNICIAN<br>sees the day, what to load<br>and where each part is"]
  T --> R["Technician reports<br>what was done"]
  R --> Q{"Fixed?"}
  Q -- "No: part missing" --> W["Visit stays open,<br>the part is located,<br>a return is proposed"]
  W --> O
  Q -- "Yes" --> K["CUSTOMER<br>confirms it works"]
  K -- "Still broken" --> O
  K -- "Works, or no answer<br>in two days" --> I["Code calculates the invoice<br>from contract and price list"]
  I --> D{"Any doubt?"}
  D -- "Yes" --> P["OFFICE reviews it"]
  D -- "No" --> X["Ready to export<br>Paris: Sage columns<br>Lyon: EBP columns"]
  P --> X
  X --> Y["CUSTOMER sees what is due<br>and by when.<br>OFFICE sees it as pending<br>until it is paid"]
  R --> L["The parts model learns<br>from this visit"]
  L -.-> S
```

### Customer
1. Opens the page and picks one of their own machines from a list.
2. Picks what fails from the options that fit that machine, or writes it. Two yes/no questions set the urgency: is food at risk, and is the kitchen stopped?
3. Picks the time slots that suit them.
4. Follows the visit on the same page, without calling. See [below](#when-is-the-technician-coming).
5. Confirms that the machine works, and sees the invoice and its due date. See [below](#closing-and-getting-paid).

The web is the normal way in. **The phone stays for emergencies**, and the office fills in the same form during the call. Brévane already has a portal, only for Premium customers, and even they used it for just 53 of 624 Paris breakdowns. Ours is open to everyone and must be faster than calling.

### Office
1. Sees the requests sorted by urgency, each with its contract, priority and likely parts.
2. Sees up to three technicians, best first, with the reasons. Confirms in one click or picks another.
3. Reviews only the invoices marked as doubtful.
4. Sees what is pending payment, what is late, and the next step for each one.

### Technician
Phone screen, large buttons.
1. Sees the visits of the day, in order.
2. Sees for each one the likely parts, how likely, and where each one is: own van, warehouse, a colleague's van or the other site. Can add parts.
3. Taps "On my way" when leaving, checks the minutes, and taps "I have arrived" at the door.
4. At the end, says or writes what was done and confirms what the app understood.

### When is the technician coming?
Today the customer calls, customer service has no answer and calls the scheduler, who spends 1 h 30 a day on it.

Telling the customer only when the technician leaves would come too late for most: **just 12% of these calls happen on the day of the visit**, 25% the day before and 63% earlier. So the page always has an answer:

| Moment | What the customer sees |
|---|---|
| Request sent | "Received", with the date we aim for |
| Technician assigned | Name, day and two-hour slot |
| Part missing | "Waiting for a part", and the new date once there is one |
| "On my way" | "Arriving at about 14:35" |
| Slot about to pass and nobody has left | "Running late", and the office is warned |
| Arrived, done | What was done |

**The arrival time comes from the technician.** "On my way" suggests 43 minutes, the usual Paris trip, next to a link that opens the address in their maps app. They correct it with − and + and confirm. A fixed guess would miss by more than 20 minutes in 3 trips out of 10. The customer sees a margin of 10 minutes either side.

The demo shows the change on the customer's screen and as a browser notification if they allow it. Text messages need a paid provider, so they are a next step.

### Closing and getting paid
The visit closes twice: the technician says what was done, then the customer says whether it works.

| Customer's answer | What happens |
|---|---|
| "Yes, it works" | The visit is closed. The customer sees each line of the invoice, why it is charged, and the due date 30 days later |
| "No, still broken" | It goes back to the office as a return visit. The invoice waits until a person looks at it |
| No answer in two working days | The invoice goes out anyway, and the customer can still dispute it |

**The invoice never waits for a customer who does not answer.** Otherwise we would create a new way to miss the six-week limit.

Confirming on the spot also prevents disputes. Each "I am under contract" complaint costs collections 30 minutes; here the contract is already applied and the reason is written next to each line.

**Then the office sees it as pending until a person marks it as paid.** The steps get firmer with time:

| When | Step | Who decides |
|---|---|---|
| 5 days before the due date | Friendly notice on the customer's page | Automatic |
| 1 day late | Reminder with the invoice | Automatic |
| 15 days late | Second reminder, which mentions the legal late fees | Automatic, except chains and disputed invoices |
| 30 days late | Draft of a formal notice (*mise en demeure*) | A person reviews and sends it |
| After that | Lawyer or collection agency | A person |

No step is skipped or repeated: the books say how many reminders each invoice had, and an invoice that was never chased starts with the first one, however late it is. How the customer pays moves the dates: a formal notice at 60 days for those who pay late but pay, and at 15 days for those with an invoice open for more than 90 days. The office calls first where most money is at risk: the amount times the share of similar invoices that stayed unpaid. The tests are in `analysis/revenue_check.py`.

**Firm, not threatening.** 61% of visit invoices are paid late, by 29 days on average, but only 3% are still unpaid after six months. Most customers are slow, not refusing to pay. Chains have said they will leave if pushed, so a person handles them.

French law gives a business €40 per late invoice plus interest, if its invoices and terms say so. We show it only as something to check with Brévane's lawyer, and never add it on our own.

**The pending list starts with the real overdue visit invoices** of both sites, each with its next step, so the office screen is useful from the first minute and not only for new requests.

What it is worth: this brings cash in sooner. It does not raise the yearly result. The day counts are our proposal and can be changed.

## 3. The decisions the app makes

| Decision | How | Who has the last word |
|---|---|---|
| What is failing | Word-count classifier trained on past requests (`app/symptoms.py`); Claude Haiku 5.5 (`app/report.py`) when it meets words it does not know, in any language | Customer sees the fault before sending and can pick another from the list |
| Which parts to load | Counts over past breakdowns with the same symptom, machine type and brand (`app/parts.py`) | Technician |
| Where the part is | November stock count of vans and warehouses | Technician |
| Who goes | Scores distance, part, level and workload (`app/dispatch.py`) | Office |
| What the technician did | AI model turns the sentence into parts, minutes and outcome | Technician confirms |
| How much to bill | Contract and price list, in code | Office, when there is a doubt |
| Whether it is fixed | Technician's report, then the customer's answer | Customer |
| When to chase a payment | Days late, in code | A person, from the formal notice on |

### Where an AI model is used
Only on text, and a person always confirms the result.

| Moment | AI model | Without a key |
|---|---|---|
| The technician finishes | **Needed.** Turns the sentence into parts, minutes and outcome | The technician picks them with buttons |
| The customer writes instead of picking | Only when our own classifier does not know all the words. The customer sees the fault before sending and can change it | Our classifier decides when it is sure; otherwise the office reads the customer's words |

**Written or spoken, one text box.** The technician taps "Dictate" and speaks, or types. The browser turns speech into text at no cost, in the language of the screen (French or English), and the report is filled in when they stop talking. Chrome and Safari can do it; elsewhere the button is hidden and the text box does the same job. The browser may send the audio to its maker's speech service (Google, Apple). Our model only ever receives text, so we need no paid speech service. To test on a real phone before the demo.

Parts, who goes, the invoice and payment steps use no AI model: they are counts and rules in code.

The answer is checked in code before anyone sees it: each part must exist in the catalogue and the minutes must be plausible. Otherwise the technician fills it in by hand. The key lives in Render's settings and in a local `.env`, never in the repo.

### Which request goes first: urgency
1. P1 first: food at risk or the kitchen stopped during service. Then P2, then P3. These are Brévane's own definitions.
2. Within each level, the one whose deadline is closest: 4 hours for a Premium P1, 24 or 48 working hours for Confort and Essentiel, same day for a P1 and 24 hours for a P2 without a contract. A contract never promises later than that, and a customer who chooses a later day gets that day as the deadline.
3. Then the one that has waited longest.

### Who goes: closest, then best equipped
Only technicians of that site who work that day and are free in one of the customer's slots. Each one gets points, and the screen shows where they come from:

| Reason | Points |
|---|---|
| Arrives before the promised deadline | +100 |
| Carries a likely part in the van | up to +40, by how likely the part is |
| Did the first visit, for a return visit | +15 |
| Senior, or experienced | +10, +5 |
| Each hour an urgent customer waits (P1 only) | −4 |
| Each visit already booked that day | −5 |
| Each kilometre of detour | −3 |

Specialty (refrigeration or kitchen) is shown but gives no points: in the data, technicians of the other specialty fix it the first time just as often.

**Nearby jobs on the same day.** When the customer offers several slots, we suggest the one where a technician will already be nearby. 85% of Paris breakdowns have another one in the same postcode requested within a day, so there are usually several candidates and the part breaks the tie.

We group by place and not by type of fault. Two similar breakdowns rarely need the same part: 82 of 2,442 pairs did. The exception is a return visit, where the part is already known.

Distances come from geocoded addresses, in a straight line times 1.3, with no traffic. Replaying the 190 visits of 1-5 December, the dispatcher needs **29% fewer estimated kilometres** than the office's schedule (2,756 against 3,871), and 15 visits find their part already in the van against 2. It keeps every day and slot, and changes the technician on 146 visits. The cost: the same technician returns on 23 of 88 return visits, against 68 today. The office can always keep the first technician. Run `python3 analysis/dispatch_check.py` to repeat it.

The weights are our own judgement, not something the data proves. The screen shows the reasons. A Paris technician makes about two visits a day, each with a two-hour slot, so **choosing who goes matters more than ordering the stops**.

### Why not just renew the van kit
All 62 vans carry the same list of 36 references from 2019. It holds 29% of the parts that breakdowns need, and only 6% of those that stall them.

| | Parts needed that it covers | One unit of each, per van |
|---|---|---|
| Kit of 2019 | 29% | €1,241 |
| The 36 most used parts | 66% | €4,071 |

A better kit works, but filling 62 vans with those 36 parts costs about €250,000 and Brévane cannot invest more than €10,000 without approval. Even the kit that costs no more than today's takes €168,276 of purchases for 62 vans (`app/kit.py`), so it starts with a pilot: 3 vans in Paris for €8,115, then the court's approval for the rest. So we load what each visit is likely to need, starting with parts the company already owns. The new kit list comes free from the same counts, and it is our next step for the CEO.

### When an invoice is doubtful
- The technician's words name a part that is on no line of the invoice. Almost every part exists in several references, so the technician picks it from the few that fit; if they do not, the office does.
- A part is not in the catalogue.
- The duration is zero, negative or over 8 hours.
- The total does not match a second calculation of the price.

A doubtful invoice stays in the office. The customer can confirm that the machine works, but is not asked to pay until a person has corrected or approved it.

### How it learns
Every confirmed visit adds one case to the counts, so the next similar breakdown shows updated odds. A visit whose cause or part is unclear teaches nothing, and a repair the customer reports as still broken is forgotten. The return visit that fixes it is learned instead. One breakdown is one case, however many visits it takes, and every part the repair used counts once. The technician's screen shows the change.

A replay of the 24 months (`app/learning.py`) is at `#learn`, kept off the office screen: it is evidence for the jury, not daily work. Each month the model first answers breakdowns it has not seen, then learns from them. Next to it run models that stopped learning after 1, 3 and 12 months. The server works it out when it starts.

## 4. Does it work? What we measured

| Question | Result |
|---|---|
| Can the missing part be predicted? | Our three suggestions had the right type of part in **95%** of 1,898 stalled breakdowns the model had not seen, and the exact reference in **71%**. A fixed kit per brand gets 50% and 38% |
| Why not more on the exact reference? | The data does not say which one it is. The best of 48 variants reaches 72%, and so does a model told the real fault and the whole history |
| Would another kind of AI do better? | Not that we found. A neural network gets 70.1% against our 71.4%, a tie. Claude Haiku gets 30% without Brévane's history. All tests in [model.md](model.md) |
| Does it work in both sites? | 71% Paris, 73% Lyon |
| Does it improve with history? | 58% with one month of history, 71% with eighteen |
| Does it know when it may be wrong? | Yes, in three levels. From June to November, high reliability found the part 76% of the time, medium 68%, low 65% (only 109 visits) |
| Is the predicted part available? | Only half the time in the site's own warehouse. That is why we also search vans and the other site |
| Are parts stuck elsewhere in the company? | 29 of the 43 visits waiting for a part on 1-5 December |
| Does our invoice match theirs? | 98% Paris, 90% Lyon |

### What we must not claim
- **"95% accuracy" on its own.** It is the right *type* of part among three suggestions, an easier question than the exact reference (71%). Always say both.
- **That each retraining is a big jump.** With 18 months already learned, retraining every month gives 71.7% against 71.4%. The loop shows its worth against a model trained once and left alone: 71.5% against 63.5% if it stopped after 3 months, and 68.6% after 12. Always say which one we compare with.
- **That we beat neural networks or LLMs.** We tied with one small network and tried one LLM with one prompt.
- **That it diagnoses.** Two breakdowns in three need no part. We show odds and the technician decides.
- **Minutes saved on the road.** Travel time in this data does not change with distance. We can quote estimated kilometres, as an estimate.
- **That we fix the debt.** We chase visit invoices: 89% of the overdue invoices but 29% of the money.
- **99.8% accuracy on customer text.** The texts are synthetic and repetitive. Real customers write worse.
- **That every return visit disappears.** At most 37% of stalled breakdowns had the part both predicted and in stock, and only if all three parts were always loaded.

## 5. Interpreting the results

The [figures](figures.md) and [supporting evidence](evidence.md) describe the synthetic dataset. The [dispatch example](dispatch-demo.md) shows how the app uses those records. Actual savings would need to be measured in a field pilot.

## 6. Paris and Lyon

Same screens, same steps, two outputs. We do not merge the two systems.

**What Paris records and Lyon does not**, in finished breakdowns:

| | Paris | Lyon | How the app fills the gap |
|---|---|---|---|
| Machine identified | 95% | 54% | The customer picks it from their list |
| Priority | 100% | 69% | The two urgency questions |
| Type of fault | 73% | Never | The customer's answer, or their text |
| Time of arrival | 100% | Never | "I have arrived" button |
| Travel time | 100% | Never | "On my way" button |
| Report | App | Paper, typed 9 days later on average | Same phone screen as Paris |

**What both already have**, and is all the app needs to start: addresses, machines, contracts, warehouse and van stock, technicians' calendar and the 1-5 December schedule, where every visit names its machine and technician. Distance is worked out from the addresses, so Lyon does not need past travel times.

**What stays different:**

| | Paris | Lyon |
|---|---|---|
| Prices | Call-out €79, labour €92/h | Call-out €69, labour €86/h |
| Invoice export | Sage columns, commas | EBP columns, semicolons and decimal commas |

We have no access to Sage or EBP. We export files with their columns and say so.

## 7. How it is built

```mermaid
flowchart LR
  D["data/<br>organisers' exports"] -- "read once at start" --> A["app/server.py<br>API, rules and models"]
  A <--> P1["Customer"]
  A <--> P2["Office"]
  A <--> P3["Technician"]
  A -- "technician's report,<br>unclear customer text" --> M["AI model"]
  M -- "parts, minutes, outcome,<br>fault code" --> A
```

- **Python standard library and plain HTML, CSS and JavaScript.** Nothing to install, and we can both explain every file.
- **One server, one address.** The three screens share the same live requests, so what the customer sends appears in the office.
- **The server reads the organisers' files when it starts** and learns from them, with no intermediate file. It peaks at about 230 MB on our laptop; the free Render plan has 512 MB.
- **The app's clock is Tuesday 1 December 2026, 9:30 am**, when the schedule was exported. It is written on screen.
- **Requests live in memory** and reset when the server restarts. Enough for a demo; a real version needs a database.
- **No login, as the rules require.** A real version would send each customer a private link.
- **Each action is logged** with who did it, and each figure links to its source file and row.

### Files

| File | What it does | State |
|---|---|---|
| `app/parts.py` | Suggests parts and learns | Done and measured (Fabian) |
| `app/learning.py` | Replays 24 months of exams and lessons, for the learning screen | Done (Fabian) |
| `app/symptoms.py` | Customer text to fault code | Done and measured |
| `app/dispatch.py` | Sorts requests by urgency and proposes who goes | Done (Pau) and tested on the December schedule |
| `app/geo/clients.csv` | Coordinates of each customer, from the French government's address service | Done (Pau) |
| `app/core.py` | The state of the demo: requests, statuses, where the part is and the invoice | Working end to end (Fabian); tests in `tests/test_workflow.py` |
| `app/rules.py` | Contract, invoice line by line, doubts, where the part is, payment steps, contract offers and renewals | Done (Pau), checked by `analysis/rules_check.py`. The app uses its payment steps; where the part is and the invoice on screen still come from `core.py` |
| `app/revenue.py` | Visits not billed yet, contract offer on the invoice, leak-check letters, how each customer pays and the collection queue | Done (Pau), checked by `analysis/revenue_check.py`. All of it is on the office's Invoices tab, except the payer profiles, which only set the order and the steps |
| `app/live.py`, `app/live_state.py` | Live dispatch: proposals, parts set aside, delays, absences and cancelled visits; saves the state of the demo | Working (Pau); tests in `analysis/test_live.py` |
| `app/kit.py` | A van kit for the same money, chosen on past visits, and a pilot under €10k | Done (Pau), on the learning page; checked by `analysis/kit_check.py` |
| `app/scenarios.py`, `app/balance.py`, `app/route_map.py` | The December schedule against our dispatcher, with the route map | Done (Pau); tests in `analysis/` |
| `app/export.py` | Invoices as a file with Sage's columns for Paris and EBP's for Lyon | Done; importing it into Sage or EBP is not tested |
| `app/report.py` | Technician's sentence to parts, minutes and outcome; customer's words to a fault code when the classifier is not sure | Done and tested with the real model |
| `app/server.py` | API and pages | Working and online (Fabian) |
| `app/static/` | One page with the three screens and the learning screen: `index.html`, `app.js`, `learn.js`, `app.css`. French, with an English switch | Working and online (Fabian) |

### API
Agreed first, so we can work at the same time.

| Call | Used by | What it does |
|---|---|---|
| `GET /api/meta` | All | The app's date, days and slots, the catalogue, and whether the AI model is available |
| `GET /api/customers` | Customer | Example customers of both sites, or a search by name with `?q=` |
| `GET /api/customers/{ref}` | Customer | Their machines, contract and open requests |
| `POST /api/requests` | Customer, office | New request: machine, symptom or text, slots |
| `POST /api/understand` | Customer | The fault code behind the customer's own words, by our classifier or, when it is not sure, by the AI model |
| `GET /api/office` | Office | Requests to schedule, visits of the day, awaited parts, invoices to review and to collect, and the log |
| `GET /api/technicians` | Technician | Technicians of both sites with their visits |
| `GET /api/requests/{id}` | All | One request with likely parts and recommended technicians |
| `POST /api/requests/{id}/assign` | Office | Technician and slot |
| `GET /api/learning` | Office | The 24 months replayed, and what visits closed today have taught |
| `GET /api/technicians/{id}/day` | Technician | Visits of the day, with parts and where they are |
| `POST /api/requests/{id}/parts` | Technician | Parts added to the load |
| `POST /api/requests/{id}/reserve` | Office | Sets aside the part a scheduled visit waits for, or releases it |
| `POST /api/requests/{id}/travel` | Technician | "On my way" with minutes, or "I have arrived" |
| `POST /api/requests/{id}/report` | Technician | Text in; parts, minutes and outcome out, to confirm |
| `POST /api/requests/{id}/close` | Technician | Confirmed report: invoice or return visit |
| `POST /api/requests/{id}/invoice` | Office | Approve or correct |
| `POST /api/requests/{id}/confirm` | Customer | "It works" or "still broken" |
| `POST /api/requests/{id}/paid` | Office | Marks the invoice as paid |
| `POST /api/requests/{id}/receive` | Office | Records that the missing part arrived |
| `POST /api/requests/{id}/delay` | Technician | "I am running late", in minutes |
| `POST /api/requests/{id}/cancel` | Customer | Cancels a request |
| `POST /api/availability` | Office | A technician is absent one day |
| `POST /api/dispatch` | Office | Dispatch settings: detour limit and automatic mode |
| `POST /api/follow` | Office | Marks a contract proposal or leak-check letter as sent, or adds the check to a visit |
| `GET /api/scenarios` | Office | The December schedule against our dispatcher |
| `GET /api/kit` | Learning page | The proposed van kit |
| `GET /api/export/{site}` | Office | Approved invoices in that site's columns |

A request moves through: `received` → `assigned` → `on_the_way` → `on_site` → `done` → `to_review` or `ready` → `invoiced` → `paid`. `done` lasts until the customer answers or two working days pass; "still broken" sends it back to `received`. If a part is missing: `on_site` → `waiting_part` → `assigned`.
