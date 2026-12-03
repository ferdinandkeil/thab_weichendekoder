# Reference export (TC-CONV-06)

Fixture for TC-CONV-06 (`docs/test_cases.md`): checks the `.bin` reader of
`tools/capture_to_edges.py` against the oscilloscope's own CSV export. How it
was made is recorded in D-029 (`docs/decisions.md`).

- Source: the first record of the capture session on 2026-12-02 (Rigol
  MHO98, CH1, connection A, 50 MSa/s, 50 Mpts). That record is an MS2 track
  signal with MM accessory commands and an mfx locomotive.
- `reference.csv`: the first 50 001 lines of the oscilloscope's CSV export:
  the header line `CH1V,t0 =…, tInc = …,` and 50 000 values in volts. The
  lines are unchanged.
- `reference.bin`: the same 50 000 samples (1 ms) in the oscilloscope's
  binary format.
  - Changed: the file size, the number of points and the buffer size, to fit
    the shorter data. The serial number after `MHO98:` in the model field is
    replaced by zeros.
  - Not changed: every other header byte and all data bytes.

These are the only raw oscilloscope data in the repository (D-028). They are
not modified after the commit that added them.
