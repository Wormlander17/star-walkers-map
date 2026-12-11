Pedestrian Star Map prototype (WFEO Hackathon 2027, Challenge 3)

Run order, from the folder that holds star_map_data:
1. get_photos.py        road shapes (OpenStreetMap) and photos (Mapillary). Needs MAPILLARY_TOKEN and user_token.txt
                        (get_user_token.py makes user_token.txt).
2. label_photos.py      AI vision labels per road piece. Needs ANTHROPIC_API_KEY. Tested end to end with a stand in API,
                        NOT yet run against the live API. labels_raw.txt holds the labels used so far (made by Claude
                        looking at the photos; 97 footpath labels re checked, 3 changed; the old file is labels_raw_before_recheck.txt).
                        A person then labelled 30 random pieces blind (labels_human_raw.txt): footpath agreement 13/30, and 11/14 where both gave a clear answer;
                        3 skywalks the AI missed were corrected (labels_raw_before_human_check.txt is the file before).
   FREE alternative to the API: python make_label_check.py builds label_check.html (30 random pieces, our labels hidden).
                        A teammate fills it in, downloads labels_human_raw.txt, then: python compare_labels.py labels_raw.txt labels_human_raw.txt
   compare_labels.py    after label_photos.py: python compare_labels.py labels_raw.txt labels_vlm_raw.txt  (agreement per question).
3. mapillary_trips.py   real operating speeds from Mapillary photo sequences (speed only, not braking). Then:
                        set NM_SPEED_ONLY=1, python near_miss.py near_miss_trips_mapillary star_map_data mapillary,
                        copy mapillary_speed_by_segment.csv near_miss_speed_by_segment.csv
4. score.py             labels + speeds -> prototype stars, ranked fixes, footpath gap totals and cost range.
5. near_miss.py         hard braking events from phyphox GPS trips (PHYPHOX_GUIDE.txt). The demo uses FAKE trips (make_demo_trips.py).
6. check_demonstrator.py  compares score.py with the iRAP Star Rating Demonstrator on 10 reference streets, using
                        demonstrator_results.csv (numbers read from the Demonstrator, 26 Nov 2026; how they were read: demonstrator_sweeps.txt).
7. build_page.py        builds the map page (needs Pillow): site/ and pedestrian_star_map_offline.html.
8. test_all.py          self checks.

Star scale: iRAP v3.10 pedestrian bands (5 stars below score 3, 4 below 9, 3 below 24, 2 below 54, 1 above). Multipliers were read from the
Demonstrator one factor at a time. Same whole star as the Demonstrator on 10 of 10 test streets. Vehicle flow is assumed 20,000 a day (not visible in photos).
Pedestrian activity does not change stars (iRAP rates risk per person); it only ranks fixes.
Costs: footpath Rs 0.9 to 2 crore per km from two published figures; other costs are assumptions (see the page cost note).
Photos: Images from Mapillary, CC BY-SA 4.0. Roads: OpenStreetMap contributors, ODbL.
