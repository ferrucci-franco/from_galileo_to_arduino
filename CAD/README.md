# 3D printing files — summary of the G-code settings

This table is generated from the comments that Creality Print writes in each `.gcode` file. It lists the settings needed to reprint a part without slicing it again.

## Common settings (all files)
| Setting | Value |
|---|---|
| Slicer | Creality Print V5.1.0.9484 (files sliced July–October 2024) |
| Printable volume in the G-code | 220 × 220 × 250 mm (Creality K1 bed size) |
| Nozzle | 0.4 mm |
| Material | PLA (Creality), 1.75 mm |
| Nozzle temperature | 240 °C, except `ver_00/base`: 230 °C (same value for the first layer) |
| Bed | High Temp Plate, 60 °C |
| Layer height | 0.2 mm (first layer 0.2 mm) |
| Infill pattern | grid |

Note: in the files sliced from August 2024 on, the `printer_model` field of the G-code says "K2 plus", but the printable volume is still 220 × 220 × 250 mm, i.e. the K1 bed. Files whose name starts with `K1-0.4_` are Creality Print projects (`.cxprj`) for the K1 with a 0.4 mm nozzle.

**Pauses**: some files contain a `PAUSE` command: the printer stops at the height given in the column "Pause at Z" and waits until the print is resumed from the printer. `ver_01/box` has a version with the pause and a version without it (`_no_pause`).

**Printing on another printer**: these G-code files only fit the K1 (or a printer with the same bed and start G-code). For any other printer, slice the `.step`, `.stl` or `.3mf` file of the same folder with the settings above.

## Files
Columns: objects = number of objects on the plate; walls = number of wall loops; time and filament = slicer estimates.


### ver_00

| Folder | G-code file | Objects | Walls | Infill | Supports | Pause at Z (mm) | Time | Filament (g) |
|---|---|---|---|---|---|---|---|---|
| `base` | `base_01 v8.step.gcode` | 1 | 3 | 25% | normal | — | 3h 23m 31s | 181 |
| `box` | `base_01_box v46.step.gcode` | 1 | 3 | 20% | normal | 8 | 3h 47m 50s | 168 |
| `box_cover` | `base_01_cover v39.stl.gcode` | 1 | 3 | 20% | no | 6.6 | 1h 3m 20s | 41 |
| `clamps/v00` | `vice_03 v3.stl.gcode` | 4 | 3 | 30% | normal | — | 38m 18s | 25 |
| `clamps/v01` | `vice_04 v5.step.gcode` | 1 | 3 | 40% | tree (manual) | — | 52m 54s | 16 |
| `clamps_handle` | `vice_handle_01 v3.stl.gcode` | 2 | 3 | 30% | normal | — | 15m 38s | 6 |
| `display_support` | `base_01_display_support v43.stl.gcode` | 1 | 3 | 20% | normal | — | 12m 49s | 8 |
| `encoder_holder` | `base_01 v15.step.gcode` | 1 | 3 | 25% | normal | — | 16m 55s | 7 |
| `nut_bolt_tube_tools` | `m8_tube_tool_01 v4.stl.gcode` | 2 | 3 | 30% | normal | — | 18m 7s | 11 |
| `shaft` | `shaft_02 v3.stl.gcode` | 1 | 3 | 30% | normal | — | 1h 21m 22s | 31 |
| `weight_long` | `weight_03 v6.stl.gcode` | 1 | 3 | 25% | no | 10.2, 51 | 47m 24s | 34 |
| `weight_short` | `weight_04 v2.stl.gcode` | 1 | 3 | 25% | no | 10.4, 35.8 | 36m 28s | 25 |

### ver_01

| Folder | G-code file | Objects | Walls | Infill | Supports | Pause at Z (mm) | Time | Filament (g) |
|---|---|---|---|---|---|---|---|---|
| `arduino_stands` | `box v14 arduino stand.step.gcode` | 4 | 3 | 25% | no | 5.2 | 7m 49s | 3 |
| `arduino_stands_x12` | `box v14 arduino stand.step_x12.gcode` | 12 | 3 | 100% | no | 5.2 | 21m 55s | 11 |
| `base` | `base_only v8.stl.gcode` | 1 | 4 | 30% | tree | 11.2 | 5h 48m 39s | 289 |
| `box` | `box v11.step.gcode` | 1 | 4 | 25% | tree | 11.2 | 5h 0m 7s | 229 |
| `box` | `box v11.step_no_pause.gcode` | 1 | 4 | 25% | tree | — | 5h 0m 7s | 229 |
| `box_v2` | `box v16.step.gcode` | 1 | 3 | 25% | normal | — | 3h 48m 0s | 200 |
| `cover` | `box v11 cover.step.gcode` | 1 | 4 | 25% | no | 6.6 | 1h 20m 14s | 55 |
| `cover_support` | `box v11 cover support.step_x2.gcode` | 2 | 4 | 25% | tree | — | 28m 7s | 17 |
| `cover_v2` | `box v14 cover.step.gcode` | 1 | 4 | 25% | no | 9.6 | 1h 19m 45s | 55 |
| `cover_v3` | `box v16 cover.3mf.gcode` | 1 | 3 | 25% | no | 9.8 | 1h 8m 22s | 52 |
| `cover_v3_x2` | `box v16 cover_x2.cxprj.gcode` | 2 | 3 | 25% | no | 9.8 | 2h 16m 48s | 105 |
| `encoder_holder_sick_x2` | `encoder_support_Sick v2.step.gcode` | 2 | 4 | 35% | normal | — | 34m 31s | 17 |
| `encoder_holder_x6` | `base_01 v15_encoder_x6.step.gcode` | 6 | 4 | 30% | normal | — | 1h 42m 56s | 49 |
| `shaft` | `shaft_03 v4.step.gcode` | 1 | 4 | 40% | normal | — | 1h 28m 59s | 33 |
| `shaft_v2_and_female_insert_test` | `shaft_04_female_insert_encoder v4.step_test.gcode` | 2 | 3 | 35% | normal | — | 9m 47s | 4 |
| `shaft_v2_and_female_insert_test` | `shaft_04_female_insert_encoder v5.step_test.gcode` | 1 | 3 | 35% | normal | — | 11m 5s | 2 |
| `shaft_v2_and_female_insert_x2` | `shaft_04_female_insert_encoder v5.step_x2.gcode` | 2 | 3 | 35% | normal | — | 1h 50m 55s | 47 |
| `shaft_v2_and_female_insert_x9` | `shaft_v2_and_female_insert.gcode` | 9 | 3 | 35% | normal | — | 6h 51m 14s | 213 |
| `support_horizontal` | `support_horizontal v2.step.gcode` | 1 | 3 | 25% | tree | — | 1h 13m 43s | 62 |
| `support_horizontal_x6` | `support_horizontal v2.step_x6.gcode` | 6 | 3 | 30% | normal | — | 6h 50m 4s | 397 |
| `support_vertical` | `support_vertical v2.step.gcode` | 1 | 4 | 30% | tree | — | 55m 10s | 41 |
| `tool` | `m6_tube_tool_02 v3.step.gcode` | 8 | 3 | 35% | no | — | 1h 12m 46s | 43 |
| `weight` | `weight_05 v3 base.step.gcode` | 2 | 3 | 35% | no | 9.8 | 31m 58s | 25 |
| `weight_x6` | `weight_05 v3 base.step_x6.gcode` | 12 | 3 | 35% | no | 9.8 | 3h 8m 2s | 149 |
