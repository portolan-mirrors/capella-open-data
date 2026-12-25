# COG check of the Capella GEO and GEC GeoTIFFs

Run on 2026-12-24 by `tools/cog_sample.py` with rio-cogeo. 72 files, up to 2 per product type, imaging mode and year, seed 165. 0 of 72 pass `rio cogeo validate`.

Errors reported, with the number of files that show each:

| Error | Files |
|---|---|
| The offset of the first block of overview of index N should be after the one of the overview of index N | 72 |
| The offset of the first block of the main resolution image should be after the one of the overview of index N | 3 |

Block size and compression, from `gdalinfo`: 512x512, DEFLATE in 72 files. Files with internal overviews: 72 of 72.

Every error is about the order of the data blocks: the validator wants the smallest overview stored first. No file reports missing tiling, missing overviews, or an IFD after the image data.

| Product | Mode | Year | Item | Layout | Valid | Errors |
|---|---|---|---|---|---|---|
| GEC | sliding_spotlight | 2021 | `CAPELLA_C03_SS_GEC_HH_20210327001502_20210327001516` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | sliding_spotlight | 2021 | `CAPELLA_C02_SS_GEC_HH_20210926061004_20210926061020` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | sliding_spotlight | 2022 | `CAPELLA_C06_SS_GEC_HH_20221122163137_20221122163151` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | sliding_spotlight | 2022 | `CAPELLA_C03_SS_GEC_HH_20220930212640_20220930212652` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | sliding_spotlight | 2023 | `CAPELLA_C06_SS_GEC_HH_20230507023523_20230507023537` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | sliding_spotlight | 2023 | `CAPELLA_C06_SS_GEC_HH_20230607164219_20230607164233` | 512x512, DEFLATE, 4 overviews | no | 1 |
| GEC | sliding_spotlight | 2024 | `CAPELLA_C15_SS_GEC_HH_20240820075511_20240820075524` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | sliding_spotlight | 2024 | `CAPELLA_C09_SS_GEC_HH_20240816221612_20240816221628` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | sliding_spotlight | 2025 | `CAPELLA_C09_SS_GEC_HH_20250210190308_20250210190322` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEC | sliding_spotlight | 2025 | `CAPELLA_C14_SS_GEC_HH_20250201235639_20250201235655` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEC | sliding_spotlight | 2026 | `CAPELLA_C18_SS_GEC_HH_20260625212225_20260625212241` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEC | sliding_spotlight | 2026 | `CAPELLA_C17_SS_GEC_HH_20260212062750_20260212062805` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEC | spotlight | 2021 | `CAPELLA_C03_SP_GEC_HH_20210511101416_20210511101439` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | spotlight | 2021 | `CAPELLA_C03_SP_GEC_HH_20210815144712_20210815144733` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | spotlight | 2022 | `CAPELLA_C03_SP_GEC_HH_20220208065811_20220208065832` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | spotlight | 2022 | `CAPELLA_C06_SP_GEC_HH_20221017032649_20221017032714` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | spotlight | 2023 | `CAPELLA_C10_SP_GEC_HH_20230731182331_20230731182356` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | spotlight | 2023 | `CAPELLA_C09_SP_GEC_VV_20231201135602_20231201135629` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | spotlight | 2024 | `CAPELLA_C10_SP_GEC_HH_20240801233825_20240801233852` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | spotlight | 2024 | `CAPELLA_C13_SP_GEC_HH_20241122232546_20241122232620` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEC | spotlight | 2025 | `CAPELLA_C15_SP_GEC_HH_20250115211731_20250115211741` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | spotlight | 2025 | `CAPELLA_C13_SP_GEC_HH_20251129183323_20251129183334` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEC | spotlight | 2026 | `CAPELLA_C15_SP_GEC_HH_20260415043221_20260415043253` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEC | spotlight | 2026 | `CAPELLA_C13_SP_GEC_HH_20260313053901_20260313053913` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEC | stripmap | 2021 | `CAPELLA_C03_SM_GEC_HH_20210512034455_20210512034459` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | stripmap | 2021 | `CAPELLA_C03_SM_GEC_HH_20210404125915_20210404125919` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | stripmap | 2022 | `CAPELLA_C08_SM_GEC_HH_20220916054645_20220916054649` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | stripmap | 2022 | `CAPELLA_C03_SM_GEC_HH_20220322070756_20220322070801` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | stripmap | 2023 | `CAPELLA_C09_SM_GEC_VV_20231116131820_20231116131825` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | stripmap | 2023 | `CAPELLA_C09_SM_GEC_VV_20231108162427_20231108162431` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | stripmap | 2024 | `CAPELLA_C14_SM_GEC_VV_20241209213056_20241209213113` | 512x512, DEFLATE, 7 overviews | no | 1 |
| GEC | stripmap | 2024 | `CAPELLA_C09_SM_GEC_VV_20241116185248_20241116185250` | 512x512, DEFLATE, 4 overviews | no | 1 |
| GEC | stripmap | 2025 | `CAPELLA_C10_SM_GEC_HH_20250321234817_20250321234819` | 512x512, DEFLATE, 4 overviews | no | 1 |
| GEC | stripmap | 2025 | `CAPELLA_C15_SM_GEC_VV_20250316223405_20250316223409` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEC | stripmap | 2026 | `CAPELLA_C13_SM_GEC_HH_20261109232839_20261109232848` | 512x512, DEFLATE, 6 overviews | no | 2 |
| GEC | stripmap | 2026 | `CAPELLA_C13_SM_GEC_HH_20260207104155_20260207104201` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2021 | `CAPELLA_C03_SS_GEO_HH_20210514125401_20210514125416` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2021 | `CAPELLA_C02_SS_GEO_HH_20210420233431_20210420233446` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2022 | `CAPELLA_C03_SS_GEO_HH_20220930212640_20220930212652` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2022 | `CAPELLA_C08_SS_GEO_VV_20220227175416_20220227175429` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2023 | `CAPELLA_C06_SS_GEO_HH_20230507023523_20230507023537` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2023 | `CAPELLA_C06_SS_GEO_HH_20230607164219_20230607164233` | 512x512, DEFLATE, 4 overviews | no | 1 |
| GEO | sliding_spotlight | 2024 | `CAPELLA_C10_SS_GEO_HH_20240810235215_20240810235229` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2024 | `CAPELLA_C14_SS_GEO_HH_20240811040843_20240811040855` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2025 | `CAPELLA_C15_SS_GEO_HH_20250208061837_20250208061850` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2025 | `CAPELLA_C10_SS_GEO_HH_20250203171822_20250203171836` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | sliding_spotlight | 2026 | `CAPELLA_C13_SS_GEO_HH_20260207172508_20260207172524` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEO | sliding_spotlight | 2026 | `CAPELLA_C15_SS_GEO_HH_20260626023508_20260626023520` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | spotlight | 2021 | `CAPELLA_C03_SP_GEO_HH_20211008095729_20211008095755` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | spotlight | 2021 | `CAPELLA_C03_SP_GEO_HH_20210909173421_20210909173443` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | spotlight | 2022 | `CAPELLA_C05_SP_GEO_HH_20220204040521_20220204040546` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | spotlight | 2022 | `CAPELLA_C06_SP_GEO_VV_20220324132714_20220324132738` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | spotlight | 2023 | `CAPELLA_C08_SP_GEO_HH_20230704033437_20230704033456` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | spotlight | 2023 | `CAPELLA_C06_SP_GEO_HH_20230606033647_20230606033711` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | spotlight | 2024 | `CAPELLA_C15_SP_GEO_HH_20241120213707_20241120213746` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEO | spotlight | 2024 | `CAPELLA_C14_SP_GEO_HH_20240727081604_20240727081638` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | spotlight | 2025 | `CAPELLA_C13_SP_GEO_HH_20250518174037_20250518174049` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEO | spotlight | 2025 | `CAPELLA_C13_SP_GEO_HH_20250904092411_20250904092420` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEO | spotlight | 2026 | `CAPELLA_C15_SP_GEO_HH_20260819133532_20260819133601` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEO | spotlight | 2026 | `CAPELLA_C18_SP_GEO_VV_20260416234622_20260416234701` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEO | stripmap | 2021 | `CAPELLA_C03_SM_GEO_HH_20210416073141_20210416073145` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | stripmap | 2021 | `CAPELLA_C03_SM_GEO_HH_20210403040235_20210403040239` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | stripmap | 2022 | `CAPELLA_C06_SM_GEO_HH_20220318142552_20220318142558` | 512x512, DEFLATE, 6 overviews | no | 1 |
| GEO | stripmap | 2022 | `CAPELLA_C03_SM_GEO_HH_20220320060611_20220320060615` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | stripmap | 2023 | `CAPELLA_C09_SM_GEO_HH_20230429053609_20230429053614` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | stripmap | 2023 | `CAPELLA_C06_SM_GEO_HH_20230525153326_20230525153337` | 512x512, DEFLATE, 7 overviews | no | 1 |
| GEO | stripmap | 2024 | `CAPELLA_C14_SM_GEO_HH_20240708101348_20240708101353` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | stripmap | 2024 | `CAPELLA_C10_SM_GEO_VV_20240519073426_20240519073431` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | stripmap | 2025 | `CAPELLA_C13_SM_GEO_VV_20251030115050_20251030115055` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | stripmap | 2025 | `CAPELLA_C15_SM_GEO_VV_20250313220946_20250313220950` | 512x512, DEFLATE, 5 overviews | no | 1 |
| GEO | stripmap | 2026 | `CAPELLA_C21_SM_GEO_HH_20261217042748_20261217042753` | 512x512, DEFLATE, 5 overviews | no | 2 |
| GEO | stripmap | 2026 | `CAPELLA_C20_SM_GEO_HH_20261217193418_20261217193423` | 512x512, DEFLATE, 5 overviews | no | 2 |
