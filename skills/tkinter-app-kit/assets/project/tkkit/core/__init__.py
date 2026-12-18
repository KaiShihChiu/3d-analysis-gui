"""tkkit.core: helpers that are not user interface. Pure Python, standard library only, no tkinter,
so they run in a worker process, in a data layer, and in a test with no window.

    fingerprint   a settings fingerprint: one canonical form, a digest, and the differences between
                  two settings as sentences. For settings that must match between making a thing
                  and using it.
    batch         a batch result model: items run one after another, each done / refused / cancelled /
                  already holds, with a reason in words, numbers, skipped sub-items and totals, and a
                  plain-text and rows rendering that a table shows.

Importing `tkkit.core` imports neither.
"""
