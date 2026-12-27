#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Nodes representing more trusted imports."""

from abc import abstractmethod

from nuitka.importing.Importing import (
    locateModule,
    makeModuleUsageAttempt,
    makeParentModuleUsagesAttempts,
)
from nuitka.utils.ModuleNames import ModuleName

from .ExpressionBases import ExpressionBase


class ExpressionImportModuleMixin(object):
    __slots__ = ()

    @staticmethod
    def isExpressionImportModule():
        return True

    @abstractmethod
    def getValueName(self):
        pass


def makeHardModuleUsageAttempts(module_name, source_ref):
    module_name = ModuleName(module_name)

    (
        _module_name,
        module_filename,
        module_kind,
        finding,
    ) = locateModule(
        module_name=module_name,
        parent_package=None,
        level=0,
    )

    assert finding != "not-found", module_name
    assert _module_name == module_name, (module_name, _module_name)

    return makeParentModuleUsagesAttempts(
        makeModuleUsageAttempt(
            module_name=module_name,
            filename=module_filename,
            module_kind=module_kind,
            finding=finding,
            level=0,
            source_ref=source_ref,
            reason="import",
        )
    )


class ExpressionImportHardBase(ExpressionBase):
    # pylint: disable=abstract-method
    __slots__ = (
        "module_name",
        "finding",
        "module_kind",
        "module_filename",
        "module_usages",
    )

    def __init__(self, module_name, source_ref):
        ExpressionBase.__init__(self, source_ref)

        self.module_name = ModuleName(module_name)

        self.module_usages = makeHardModuleUsageAttempts(
            module_name=self.module_name, source_ref=self.source_ref
        )

        target_usage = self.module_usages[-1]
        assert target_usage.module_name == self.module_name
        self.module_filename = target_usage.filename
        self.module_kind = target_usage.module_kind
        self.finding = target_usage.finding

    def getModuleUsageAttempts(self):
        return self.module_usages


class ExpressionImportModuleNameHardBase(ExpressionImportHardBase):
    # pylint: disable=I0021,abstract-method

    __slots__ = ("import_name", "module_guaranteed")

    def __init__(self, module_name, import_name, module_guaranteed, source_ref):
        ExpressionImportHardBase.__init__(
            self, module_name=module_name, source_ref=source_ref
        )

        self.import_name = import_name

        self.module_guaranteed = module_guaranteed

    def getDetails(self):
        return {
            "module_name": self.module_name,
            "import_name": self.import_name,
            "module_guaranteed": self.module_guaranteed,
        }

    # TODO: Need to clean up the naming here, there are variants
    @staticmethod
    def isExpressionImportModuleNameHard():
        return True

    @staticmethod
    def hasVeryTrustedValue():
        return True

    def finalize(self):
        del self.parent

    def getModuleName(self):
        return self.module_name

    def getImportName(self):
        return self.import_name


class ExpressionImportModuleNameHardMaybeExists(ExpressionImportModuleNameHardBase):
    """Hard-coded attribute import (e.g. 'site.something') that may not exist at runtime."""

    kind = "EXPRESSION_IMPORT_MODULE_NAME_HARD_MAYBE_EXISTS"

    def computeExpressionRaw(self, trace_collection):
        trace_collection.onExceptionRaiseExit(AttributeError)
        trace_collection.onModuleUsageAttempts(self.getModuleUsageAttempts())

        return self, None, None

    @staticmethod
    def mayHaveSideEffects():
        return True

    @staticmethod
    def mayRaiseException(exception_type):
        return True

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionImportModuleNameHardExists(ExpressionImportModuleNameHardBase):
    """Hard-coded attribute import (e.g. 'sys.stdout') known to exist."""

    kind = "EXPRESSION_IMPORT_MODULE_NAME_HARD_EXISTS"

    def computeExpressionRaw(self, trace_collection):
        if not self.module_guaranteed:
            trace_collection.onExceptionRaiseExit(ImportError)

        trace_collection.onModuleUsageAttempts(self.getModuleUsageAttempts())

        return self, None, None

    def mayHaveSideEffects(self):
        return not self.module_guaranteed

    def mayRaiseException(self, exception_type):
        return not self.module_guaranteed

    def mayRaiseExceptionOperation(self):
        return not self.module_guaranteed

    def computeExpressionCallViaVariable(
        self, call_node, variable_ref_node, call_args, call_kw, trace_collection
    ):
        # Hard imports being called, generally have no problem with forward propagation.
        return self.computeExpressionCall(
            call_node=call_node,
            call_args=call_args,
            call_kw=call_kw,
            trace_collection=trace_collection,
        )


class ExpressionImportModuleNameHardExistsSpecificBase(
    ExpressionImportModuleNameHardExists
):
    """Base class for dedicated hard-coded import attribute nodes (e.g. 'importlib.import_module')."""

    @staticmethod
    def getDetails():
        return {}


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
