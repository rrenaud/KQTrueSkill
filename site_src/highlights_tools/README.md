# Highlights search index

The published viewer is a built snapshot of kq_stream_highlights upstream 2a72be0 with the berry range and game lookup link applied. `viewer_app.patch` records the App.tsx changes against that upstream revision; the berry range changes are maintained separately in KQuity's `integration/` directory.

To rebuild the compact lookup index after updating chapter files, run:

```sh
python site_src/highlights_tools/build_index.py site_src/highlights site_src/highlights/games-index.json /path/to/raw_export/game.csv
```

Then publish the updated chapter files and index together. The dates come from the supplied HiveMind game export, and player identities from the chapters. Late sets and player impact are explicitly labeled heuristics in the interface.
