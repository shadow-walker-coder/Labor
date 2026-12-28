# Editor's overrides

Put a file named `YYYY-MM-DD.json` here to change that day's Daily Insights before it sends at 7 AM ET. Every key is optional:

```json
{"theme": "question:housing", "note": "A line from the editor at the top.", "subject": "Custom subject line", "skip": true}
```

- `theme`: `week`, `consumer`, `price`, `jobs`, `companies`, `chart`, `question`, or `question:recession` / `question:housing` / `question:inflation` / `question:consumer`
- `note`: a short paragraph shown under the masthead
- `subject`: replaces the automatic subject line
- `skip`: `true` sends nothing that day
- `feature`: a short hand-written story shown after the day's data section. Keys: `kicker`, `title`, `paragraphs` (list), `bullets` (list), `link`, `link_text`, `sources` (list of `{"title": ..., "url": ...}`). All text is escaped, and links must start with `https://`.
