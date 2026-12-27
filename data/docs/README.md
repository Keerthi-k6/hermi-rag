# Document corpus

These documents were written for this project by an AI assistant. They are original text based on general
knowledge, meant as retrieval test material. They are not authoritative and have not been reviewed by subject
experts, so check the official documentation of a system before relying on a detail.

Each document has YAML front matter with these keys:

| Key | Meaning |
|---|---|
| `id` | Slug, equal to the file name without `.md` |
| `title` | Display title |
| `tags` | List of topic tags, usable as search filters |
| `license` | Always `MIT` |
| `synthetic` | `false`: the text describes real technology, unlike the generated retail data |

This README has no front matter on purpose. A loader should skip it.
