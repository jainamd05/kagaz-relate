# Data check against official sources (9 Dec 2026)

The seed data is a sample. On 9 Dec 2026 its key rules and dates were checked against the portals
it cites. Where an official page was not reachable, a third-party summary was used and the rule now
cites that summary, so the UI shows exactly where each rule came from.

| Item | In the seed | What the source says | Result |
|---|---|---|---|
| Central Sector, AICTE Pragati, AICTE Saksham deadline | 31 Dec 2026 | NSP scholarship list: student applications open till 31 Dec 2026 (verification till 31 Jan 2027) | Matches |
| SC post-matric income limit | Rs 2.5 lakh | Rs 2.5 lakh (MahaDBT summaries) | Matches |
| OBC / VJNT / SBC tuition fee income limit | Rs 8 lakh | Rs 8 lakh | Matches |
| EBC (Rajarshi Shahu) income limit and CAP | Rs 8 lakh, CAP | Rs 8 lakh, CAP admission | Matches |
| EBC category | Open, EWS | General or SEBC (Open, EWS, SEBC) | **Fixed**: SEBC added |
| EBC benefit | Up to 50% of tuition | 50% or more for boys on professional courses; **100% for girls** | **Fixed** |
| Panjabrao Deshmukh hostel allowance: who can apply | Any category; registered labourer or marginal farmer parent, income up to Rs 8 lakh | Open (EBC/EWS) or SEBC only; CAP admission; income up to Rs 8 lakh, or any income for children of registered labourers or marginal landholders | **Fixed**: category, CAP and domicile rules added; the parent rule is now part of the income rule |
| MahaDBT 2026-27 last date | 31 Jan 2027 | The portal showed no 2026-27 last date on 9 Dec 2026 | **Not confirmed**: kept as a demo assumption and labelled in the MahaDBT source note |

## Effect on the demo

* Priya (OBC) no longer qualifies for the hostel allowance, which is only for Open and SEBC students.
  She now qualifies for 3 schemes, not 4. Pragati and Central Sector are still tight.
* Aisha (Open, hostel, Rs 6.5 lakh) now qualifies for the hostel allowance; she needs a hostel certificate (2 days).
* Rahul is unchanged.

## Not checked

Processing times for certificates, office names, and the documents each scheme asks for are typical
values for Maharashtra and are labelled as sample assumptions where no portal states them.

## Sources read

* NSP scholarship list: https://scholarships.gov.in/public/All-Scholarships
* MahaDBT portal home: https://mahadbt.maharashtra.gov.in
* MahaDBT 2026-27 summary: https://www.indiascholarships.in/news/mahadbt-post-matric-scholarship-2026-27-registration-opens
* Rajarshi Shahu scheme summary: https://www.buddy4study.com/article/rajarshi-chhatrapati-shahu-maharaj-scheme
* Hostel allowance summary: https://sarkariyojana.com/scheme/dr-panjabrao-deshmukh-hostel-maintenance-allowance/
