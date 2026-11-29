# Documentation

| File | Content |
|---|---|
| [protocols.md](protocols.md) | Protocol knowledge (DCC, MM, mfx, MS2) with sources |
| [test_cases.md](test_cases.md) | Test case catalogue |
| [decisions.md](decisions.md) | Decision log |
| [info.md](info.md) | Tiny Tapeout datasheet page |
| [diagrams/](diagrams/) | WaveDrom sources and rendered SVGs |

## Timing diagrams (WaveDrom)

GitHub does not render WaveDrom, so diagrams are rendered to SVG and the SVG is
committed (D-009).

1. Write the source `docs/diagrams/<name>.json5` in [WaveDrom](https://wavedrom.com/tutorial.html)
   syntax. JSON5 allows comments: put the source of the shown values (standard and
   section, capture) in a comment at the top, as in the text.
   The [online editor](https://wavedrom.com/editor.html) uses the same renderer.
2. Render in the devcontainer:

   ```sh
   python tools/render_diagrams.py
   ```

3. Embed the SVG in the Markdown file and repeat the source in the caption:

   ```markdown
   ![DCC "1" and "0" bit](diagrams/dcc_bits.svg)

   *Figure: … Source: [RCN-210 2.1].*
   ```

4. Commit the `.json5` and the `.svg` together. The CI (`pytest` workflow) and
   test case TC-DOC-01 fail if an SVG does not match its source.

Never edit an SVG by hand.

## Other diagrams (Mermaid)

Block diagrams, state machines and flowcharts are written directly in Markdown as
`mermaid` code blocks; GitHub renders them without any tooling.
