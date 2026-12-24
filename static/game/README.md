# Item pictures

These pictures are Path of Exile 2 art. Grinding Gear Games owns them. They are copied from
[PoE2DB](https://poe2db.tw/) and are not covered by this repository's license. The site is not
affiliated with or endorsed by Grinding Gear Games, and must stay non-commercial.

`art.json` maps every item and material name to one picture. It is the only place the site looks.

- **Take them all down:** delete the `.webp` files and set `art.json` to `{}`. The planner then shows its own drawn icons.
- **Swap one:** point its name in `art.json` at another `.webp` file in this folder.
- **Add new ones after a data update:** run `python build_game_art.py`.
