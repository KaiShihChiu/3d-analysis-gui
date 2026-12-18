"""The owner's sketchpad: a page in the browser, served by this machine alone, where the owner
paints what the instrument shows (top view, cross sections, gray profiles), sees the top view
as a simulated SEM image, and sends it to the assistant.

    python -m sketchpad                 start it and open the page (http://127.0.0.1:8765/)
    python -m sketchpad.watch           wait for the next thing sent (the assistant's side)

store: the files; render: a sheet as a picture; simulate: the top view as a SEM image;
server: the page's desk; web/index.html: the page.
"""
