"""
filter_store.py - saves the user's own filters (name + matrix) in a JSON file
so they are still there the next time the app is opened.

File format (custom_filters.json, next to the scripts):
{
  "filters": [
     {"name": "My blur", "matrix": [[0.11, 0.11, 0.11], ...], "cells": [["1/9", ...], ...]},
     ...
  ]
}
`matrix` holds the numbers, `cells` the text exactly as the user typed it
(so fractions like 1/16 come back as 1/16).
"""
import json
import os

from engine import parse_matrix

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "custom_filters.json")


class FilterStore:
    def __init__(self, path=DEFAULT_PATH):
        self.path = path
        self.filters = {}            # name -> {"matrix": [[..]], "cells": [[..]]}
        self.load()

    def load(self):
        self.filters = {}
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for item in data.get("filters", []):
                name, m = str(item["name"]), item["matrix"]
                self.filters[name] = {"matrix": m,
                                      "cells": item.get("cells") or [["%g" % v for v in r] for r in m]}
        except (OSError, ValueError, KeyError, TypeError):
            # a damaged file must never stop the app from starting
            self.filters = {}

    def save(self):
        data = {"filters": [{"name": n, "matrix": v["matrix"], "cells": v["cells"]}
                            for n, v in sorted(self.filters.items())]}
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, self.path)

    def names(self):
        return sorted(self.filters)

    def add(self, name, matrix_text):
        """Parse + store.  Raises ValueError for a bad name / matrix."""
        name = name.strip()
        if not name:
            raise ValueError("Give the filter a name first.")
        m = parse_matrix(matrix_text)
        cells = [[t for t in line.replace(",", " ").split()]
                 for line in matrix_text.replace(";", "\n").splitlines() if line.strip()]
        self.filters[name] = {"matrix": m, "cells": cells}
        self.save()

    def remove(self, name):
        if name in self.filters:
            del self.filters[name]
            self.save()

    def matrix_text(self, name):
        return "\n".join(" ".join(r) for r in self.filters[name]["cells"])
