# Diagrams

| Source | Tool | Exported image | Used in |
|---|---|---|---|
| `container-diagram.eraser` | Eraser (Cloud Architecture) | `container-diagram.png` | Deck: C4 container diagram (technologies + protocols) |
| `deployment-diagram.eraser` | Eraser (Cloud Architecture) | `deployment-diagram.png` | Deck: deployment diagram (Vercel + GCP staging) |
| `database-erd.eraser` | Eraser (Entity Relationship) | `database-erd.png` | Deck: data model (7 tables) |
| `layers.eraser` | Eraser (Flow Chart) | `layers.png` | Deck: architectural style |
| `mermaid/funnel.mmd` | Mermaid | `funnel.png` | Deck: funnel state machine |

The `.eraser` files are the **source of truth** for the Eraser diagrams; keep them in sync with
what is in the Eraser workspace.

## Updating an Eraser diagram

1. In the Eraser workspace, create a diagram of the type shown above, open the code editor, and
   paste the content of the `.eraser` file.
2. Adjust the layout if needed. If you change the content in Eraser, copy the code back into the
   `.eraser` file.
3. Export it as a PNG (white background, 2x or higher) and save it here with the exact filename
   from the table, replacing the Mermaid placeholder.
4. Rebuild the deck: `../build-deck.sh`.

`build-deck.sh` only renders a Mermaid placeholder for the Eraser images when the PNG is
missing, so exported Eraser images are never overwritten. To regenerate a placeholder, delete the PNG.
