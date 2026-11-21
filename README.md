Main WebSite of all releases by ArturVesta(MNTS).

## Card links

Cards can show multiple link buttons by adding a `links` array to their `info.json`:

```json
"links": [
  { "label": "Download", "url": "https://example.com/download" },
  { "label": "Source", "url": "https://example.com/source" }
]
```

Each entry creates one button. Cards using the existing `link` property continue to show a single localized "Open" button.

Alternatively, numbered fields such as `link`, `link1`, and `link2` create separate buttons. Their optional CSS classes can be set with `linker_class`, `linker_class1`, and `linker_class2`; optional labels use `link_label`, `link_label1`, and `link_label2`.