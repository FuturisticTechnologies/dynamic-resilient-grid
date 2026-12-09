# Status palette: greyscale and colour-blindness check

Background: #FFFFFF. Thresholds: pair distance >= 0.12, contrast >= 3.0:1.
Every status also carries an icon and a text label, so a pair that is hard to tell apart by colour is still readable.

## Alias keys sharing one colour

- normal = watch = good (#0CA30C)
- elevated = warning (#FAB219)
- high = serious (#EC835A)
- critical = stress (#D03B3B)

## Pairs that are not distinct

| view         | pair                                |   distance | distinct   |
|:-------------|:------------------------------------|-----------:|:-----------|
| deuteranopia | normal/watch/good / critical/stress |      0.091 | False      |
| greyscale    | normal/watch/good / unknown         |      0.036 | False      |

## Statuses below the contrast threshold

| view         | status           |   contrast_vs_background | passes_contrast   |
|:-------------|:-----------------|-------------------------:|:------------------|
| normal       | elevated/warning |                     1.83 | False             |
| normal       | high/serious     |                     2.64 | False             |
| protanopia   | elevated/warning |                     2.06 | False             |
| deuteranopia | elevated/warning |                     1.71 | False             |
| deuteranopia | high/serious     |                     2.39 | False             |
| tritanopia   | elevated/warning |                     1.98 | False             |
| tritanopia   | high/serious     |                     2.68 | False             |

## All contrast values

| view         | status            |   contrast_vs_background | passes_contrast   |
|:-------------|:------------------|-------------------------:|:------------------|
| normal       | normal/watch/good |                     3.35 | True              |
| normal       | elevated/warning  |                     1.83 | False             |
| normal       | high/serious      |                     2.64 | False             |
| normal       | critical/stress   |                     4.8  | True              |
| normal       | unknown           |                     3.59 | True              |
| protanopia   | normal/watch/good |                     3.1  | True              |
| protanopia   | elevated/warning  |                     2.06 | False             |
| protanopia   | high/serious      |                     3.15 | True              |
| protanopia   | critical/stress   |                     6.54 | True              |
| protanopia   | unknown           |                     3.61 | True              |
| deuteranopia | normal/watch/good |                     3.55 | True              |
| deuteranopia | elevated/warning  |                     1.71 | False             |
| deuteranopia | high/serious      |                     2.39 | False             |
| deuteranopia | critical/stress   |                     4.09 | True              |
| deuteranopia | unknown           |                     3.58 | True              |
| tritanopia   | normal/watch/good |                     3.36 | True              |
| tritanopia   | elevated/warning  |                     1.98 | False             |
| tritanopia   | high/serious      |                     2.68 | False             |
| tritanopia   | critical/stress   |                     4.79 | True              |
| tritanopia   | unknown           |                     3.6  | True              |
| greyscale    | normal/watch/good |                     9.88 | True              |
| greyscale    | elevated/warning  |                     3.68 | True              |
| greyscale    | high/serious      |                     7.03 | True              |
| greyscale    | critical/stress   |                    14.16 | True              |
| greyscale    | unknown           |                    10.73 | True              |
