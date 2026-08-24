# BumpSpoof's web frontend ships as package data: every .js/.css/.html/font
# under this directory is installed with the wheel (see
# [tool.setuptools.package-data] in pyproject.toml). The package marker exists
# so setuptools treats the tree as a package; nothing imports it at runtime —
# the page is served from disk by tile_server.py.
