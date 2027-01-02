#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Shapes of Nuitka package configuration entries, from its JSON schema.

WARNING, this code is GENERATED. Modify nuitka-package-config-schema.json instead!
"""

package_config_entry_shape = (
    "object",
    {
        "module-name": ("string",),
        "override": ("enum", ("yes", "no")),
        "include-config": (
            "list",
            (
                "choice",
                (
                    ("string",),
                    (
                        "object",
                        {
                            "from": ("string",),
                            "to": ("string",),
                            "key-map": ("mapping", ("string",)),
                            "when": ("string",),
                        },
                    ),
                ),
            ),
        ),
        "parameters": (
            "list",
            (
                "object",
                {"name": ("string",), "values": ("string",), "default": ("string",)},
            ),
        ),
        "constants": ("object", {"declarations": ("mapping", ("string",))}),
        "variables": (
            "object",
            {
                "environment": ("mapping", ("string",)),
                "setup_code": ("list", ("string",)),
                "declarations": ("mapping", ("string",)),
            },
        ),
        "data-files": (
            "list",
            (
                "object",
                {
                    "dest_path": ("string",),
                    "dirs": ("list", ("string",)),
                    "raw_dirs": ("list", ("string",)),
                    "patterns": ("list", ("string",)),
                    "downloads": (
                        "list",
                        ("object", {"source": ("string",), "dest_path": ("string",)}),
                    ),
                    "empty_dirs": ("list", ("string",)),
                    "empty_dir_structures": ("list", ("string",)),
                    "include-pyi-file": ("enum", ("yes", "no")),
                    "include-metadata": ("list", ("string",)),
                    "when": ("string",),
                },
            ),
        ),
        "dlls": (
            "list",
            (
                "object",
                {
                    "from_sources": (
                        "object",
                        {
                            "source_paths": ("list", ("string",)),
                            "dest_names": ("list", ("string",)),
                        },
                    ),
                    "from_filenames": (
                        "object",
                        {
                            "relative_path": ("string",),
                            "relative_to": ("string",),
                            "prefixes": ("list", ("string",)),
                            "suffixes": ("list", ("string",)),
                            "executable": ("enum", ("yes", "no")),
                        },
                    ),
                    "by_code": (
                        "object",
                        {
                            "setup_code": ("string",),
                            "filename_code": ("string",),
                            "executable": ("enum", ("yes", "no")),
                        },
                    ),
                    "dest_path": ("string",),
                    "when": ("string",),
                },
            ),
        ),
        "anti-bloat": (
            "list",
            (
                "object",
                {
                    "description": ("string",),
                    "context": ("list", ("string",)),
                    "module_code": ("string",),
                    "replacements_plain": ("mapping", ("string",)),
                    "global_replacements_re": ("mapping", ("string",)),
                    "global_replacements": ("mapping", ("string",)),
                    "global_replacements_plain": ("mapping", ("string",)),
                    "replacements_re": ("mapping", ("string",)),
                    "replacements": ("mapping", ("string",)),
                    "change_class": ("mapping", ("string",)),
                    "global_change_function": ("mapping", ("string",)),
                    "change_function": ("mapping", ("string",)),
                    "append_result": ("string",),
                    "append_plain": ("string",),
                    "no-follow": ("mapping", ("string",)),
                    "no-auto-follow": ("mapping", ("string",)),
                    "lazy-imports": ("list", ("string",)),
                    "limit-auto-follow": ("list", ("string",)),
                    "conditional-auto-follow": ("mapping", ("string",)),
                    "bloat-mode-overrides": (
                        "mapping",
                        ("enum", ("error", "warning", "nofollow", "allow")),
                    ),
                    "annotations": ("enum", ("yes", "no")),
                    "doc_strings": ("enum", ("yes", "no")),
                    "asserts": ("enum", ("yes", "no")),
                    "frame_locals": ("list", ("string",)),
                    "when": ("string",),
                },
            ),
        ),
        "implicit-imports": (
            "list",
            (
                "object",
                {
                    "depends": ("list", ("string",)),
                    "pre-import-code": ("list", ("string",)),
                    "post-import-code": ("list", ("string",)),
                    "when": ("string",),
                },
            ),
        ),
        "options": (
            "list",
            (
                "object",
                {
                    "description": ("string",),
                    "macos_bundle": ("enum", ("yes", "no", "recommend")),
                    "support_info": (
                        "enum",
                        (
                            "error",
                            "warning",
                            "info",
                            "parameter",
                            "plugin-warning",
                            "plugin-error",
                            "perfect",
                        ),
                    ),
                    "when": ("string",),
                },
            ),
        ),
        "import-hacks": (
            "list",
            (
                "object",
                {
                    "overridden-environment-variables": ("mapping", ("string",)),
                    "force-environment-variables": ("mapping", ("string",)),
                    "package-paths": ("list", ("string",)),
                    "package-dirs": ("list", ("string",)),
                    "find-dlls-near-module": ("list", ("string",)),
                    "acceptable-missing-dlls": ("list", ("string",)),
                    "global-sys-path": ("list", ("string",)),
                    "package-system-dlls": ("enum", ("yes", "no")),
                    "recompile-extensions": ("enum", ("never", "yes", "no")),
                    "when": ("string",),
                },
            ),
        ),
    },
)

#     Part of "Nuitka", an optimizing Python compiler that is compatible and
#     integrates with CPython, but also works on its own.
#
#     Licensed under the GNU Affero General Public License, Version 3 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#        https://www.gnu.org/licenses/agpl-3.0.txt
#
#     See also: "Nuitka Runtime Library Exception, Version 1.0" in file
#     "LICENSE-RUNTIME.txt" for additional permissions granted under Section 7.
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
