# Design decisions

The first version had correct numbers but was hard to read: two charts per card, five market colours, a sidebar and long notes. This version shows one chart and one message per card. Details are behind toggles and in tooltips.

| View | First version | Now | Why |
|---|---|---|---|
| Countries | Map only | Map plus bars for the six largest countries | The map shows where, the bars show how much |
| Trend | Bars stacked in five colours | One line; one row per market on request | In a stack, only the lowest layer is easy to compare |
| Categories | Heatmap with 65 cells | Sorted bars; heatmap on request | Length is easier to compare than colour |
| Discounts | 18 red bars of equal height | 18 dots, discount axis to scale | Less ink for "nothing changes" |
| Delivery | Bars and days side by side, 23 regions | Late rate by mode; 8 regions and days on request | One message at a time |

## Rules

- **One meaning per colour.** Blue is money, red is late or losing money, orange and purple are margin below and above average, grey is neutral.
- **Quantity axes start at zero.** No dual axes, pie charts or 3D.
- **Text contrast of at least 4.5 : 1.**
- **Small samples are marked.** Countries under 100 lines and discount levels under 30 lines are grey.
- **A chart never filters itself.** Otherwise a click would remove the comparison.
- **Charts, KPIs and headlines update together**, in one callback, so a new headline never stands above an old chart.
- **No unfair comparison.** The change from 2016 to 2017 only shows when both years have orders in all twelve months.

Most of these rules are automated tests in `tests/test_design.py`.

## Known limits

- Large countries look more important on a map than small ones. This is why the bars stand next to it.
- Red and orange look similar to people with red-green colour blindness. They never appear in the same chart.
