#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""This is for use in testing, but also for user tools too."""

from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.TreeXML import convertFileToXML
from nuitka.utils.ModuleNames import ModuleName


def parseCompilationReport(filename):
    return convertFileToXML(filename)


def wasCompilationSuccessful(compilation_report):
    """Whether the report records a successful compilation."""
    return compilation_report.get("completion") == "yes"


def extractModulesUsedByModule(compilation_report, module_name):
    # Note: Avoiding usage of "xpath", to lower requirements to not need lxml.
    for module_node in compilation_report.findall("module"):
        if module_node.attrib["name"] != module_name:
            continue

        result = OrderedDict()

        for module_usage_node in module_node.find("module_usages").findall(
            "module_usage"
        ):
            entry = OrderedDict(module_usage_node.attrib)

            used_module_name = ModuleName(entry["name"])
            del entry["name"]
            entry["line"] = int(entry["line"])
            entry["excluded"] = bool(entry["finding"] == "excluded")

            result[used_module_name] = entry

        return result

    # Not found, no usages, user needs to handle that.
    return None


def _getResolvedCompilationPath(path, prefixes):
    for prefix_name, prefix_path in prefixes:
        if path.startswith(prefix_name):
            return prefix_path + path[len(prefix_name) :]

    return path


def getCompilationOutputBinary(compilation_report, prefixes):
    return _getResolvedCompilationPath(
        path=compilation_report.find("output").attrib["run_filename"], prefixes=prefixes
    )


def getCompilationOutputMode(compilation_report):
    return compilation_report.attrib["mode"]


def getCompilationPythonFlavor(compilation_report):
    return compilation_report.find("python").attrib["python_flavor"]


def getCompilationPythonVersion(compilation_report):
    """Return the Python version a compilation report was made with.

    Args:
        compilation_report: The parsed compilation report.

    Returns:
        str or None: Version like "3.11.2", or None if not recorded.
    """
    python_element = compilation_report.find("python")

    if python_element is None:
        return None

    return python_element.get("python_version")


def getEmbeddedDataFilenames(compilation_report):
    result = []

    for datafile_node in compilation_report.findall("data_file"):
        if "embed-run-time" in datafile_node.attrib["tags"].split(
            ","
        ) or "embed-compile-time" in datafile_node.attrib["tags"].split(","):
            result.append(datafile_node.attrib["name"])

    return result


def getInstallerOutputFilenameFromReport(compilation_report, prefixes):
    output_node = compilation_report.find("output")

    if output_node is None:
        return None

    installer_node = output_node.find("installer")

    if installer_node is None:
        return None

    return _getResolvedCompilationPath(
        path=installer_node.attrib["filename"], prefixes=prefixes
    )


def getInstallerBackendFromReport(compilation_report):
    output_node = compilation_report.find("output")

    if output_node is None:
        return None

    installer_node = output_node.find("installer")

    if installer_node is None:
        return None

    return installer_node.attrib.get("backend") or None


def getInstallerToolVersionFromReport(compilation_report):
    output_node = compilation_report.find("output")

    if output_node is None:
        return None

    installer_node = output_node.find("installer")

    if installer_node is None:
        return None

    return installer_node.attrib.get("tool_version") or None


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
