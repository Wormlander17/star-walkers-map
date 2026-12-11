# Pedestrian Star Map

**Team Star Walkers** | WFEO Hackathon 2027, Sustainable Transport Engineering | Challenge 3: Smart, Digital and Data Driven Transport

A free, AI assisted road safety star rating for people on foot. It turns free street photos (Mapillary) and open road data (OpenStreetMap) into an iRAP style star rating for every 100 m road piece, and a ranked list of low cost fixes. No survey vehicle is needed.

**Live map:** https://wormlander17.github.io/star-walkers-map/

## Why

Pedestrians are the most exposed road users. In Bengaluru in 2024, 246 pedestrians were killed, 27 percent of the city's road deaths. The standard tool for measuring road safety, the iRAP star rating, needs a special survey vehicle that many cities cannot afford, so most roads have never been rated.

## What it does

1. **Cuts roads into pieces.** Roads from OpenStreetMap are cut into pieces of up to 100 m. Up to three Mapillary photos within 15 m of each piece are collected, newest first.
2. **Reads the photos.** Seven simple answers per piece: footpath, marked crossing, median, street lights, speed bump, how many people walk, photo quality. If the photos do not show something clearly, the answer is "could not tell". It never guesses.
3. **Scores the risk.** Score = speed x footpath x crossing x median x lighting. Every multiplier was read from the official iRAP Star Rating Demonstrator (v3.10) by changing one thing at a time. Stars use iRAP's own pedestrian bands.
4. **Ranks fixes.** For each piece, cheap fixes (footpath, zebra or raised crossing, refuge island, speed table) are tested and ranked by risk removed, times how many people walk there, per rupee.
5. **Shows it on one map page.** `index.html` is a single file with the data and photo thumbnails inside. It works offline.

## Case study: Hosur Road and Dr M H Marigowda Road, Bengaluru

| What | Result |
| --- | --- |
| Road length | 14.2 km in 181 pieces, 168 with photos |
| 1 star | 135 pieces, 79.5 percent of the length |
| 2 stars | 22 pieces, 15.3 percent |
| 3 stars | 11 pieces, 5.2 percent |
| No footpath seen | 40 pieces, 3.3 km, roughly Rs 3.0 to 6.6 crore to build |
| Cheap fixes | 11 spaced crossing and speed table fixes, about Rs 26 lakh (36 percent of one skywalk) |

## How we checked it

- **Against iRAP:** same whole star as the Demonstrator on 10 of 10 test streets, rank agreement 1.00 (`code/check_demonstrator.py`).
- **Against a person:** a person who did not see our labels labelled 30 random pieces. Where both gave a clear footpath answer, we agreed on 11 of 14. The AI said "could not tell" on 15 of the 30 pieces and the person on 3. The person found 3 skywalks the AI had missed, and we corrected them.
- **Self checks:** `code/test_all.py`.

## Limits

- It is an estimate from photos, not an official iRAP rating.
- Photos cannot show traffic volume, so 20,000 vehicles a day is assumed for every piece. The ranking does not change, but the share at 1 star does (77 percent at 10,000 a day, 95 percent at 40,000).
- Many photos are from 2016 and 2017. The page shows the photo date.
- Only 30 pieces were checked by a person.
- Prices other than footpaths are planning assumptions until local (BBMP) rates are used.
- The hard braking layer on the map is demo data from 24 simulated trips. It only shows that the method works.

## Repository layout

```
index.html        the live map (GitHub Pages)
code/             the pipeline, labels and checks (run from inside this folder)
  get_photos.py, get_user_token.py   roads and photos (needs a free Mapillary token)
  label_photos.py                    AI labelling through an API (not run live)
  make_label_check.py, compare_labels.py   blind human label check and agreement
  score.py                           risk score, stars, ranked fixes
  build_page.py, page_template.html  builds the map page
  mapillary_trips.py, near_miss.py   optional: real speeds, hard braking
  check_demonstrator.py              comparison with the iRAP Demonstrator
  test_all.py, test_sequences.py     self checks
docs/             written submission, technical design, feasibility study, prototype description (PDF)
```

## Run it yourself

You need Python 3 and Pillow (`pip install -r requirements.txt`).

```
cd code
python test_all.py             # self checks
python check_demonstrator.py   # compare with the iRAP Demonstrator numbers
python compare_labels.py labels_raw.txt labels_human_raw.txt   # AI vs person
python score.py                # stars and ranked fixes
```

`score.py` works with the files in this repo. To rebuild the map page (`python build_page.py`) or to try another road, you need the photos: run `get_photos.py` first (it asks for your free Mapillary token and downloads the photos). The photos are not stored in this repository because they belong to their contributors. See `code/README.txt` for the full run order.

## Documents

- [Written submission](docs/Written_submission_Star_Walkers.pdf)
- [Technical Design](docs/Technical_Design_Star_Walkers.pdf)
- [Feasibility Study](docs/Feasibility_Study_Star_Walkers.pdf)
- [Prototype description](docs/Prototype_Star_Walkers.pdf)

## Data, licences and credits

- Photos: images from Mapillary contributors, CC BY SA 4.0.
- Roads: OpenStreetMap contributors, ODbL.
- Multipliers and star bands: iRAP Star Rating Demonstrator v3.10.
- Cost figures: BBMP footpath budget and skywalk costs from Deccan Herald, 2016 model footpath cost from Deccan Chronicle.
- Code: MIT licence, see `LICENSE`.

## AI use

We used Claude, an AI assistant from Anthropic, to help write the code and to label the street photos. The human label check above tests how reliable those labels are.

## Team

- Girijesh Kumar Paramsivam Rajakumar
- Mithun Ganapathy Vallinayagam
- Mohanraam Vasanthi Krishna
- Krishna Ganesh Pawar
