#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""This tool is generating node variants from Jinja templates."""

import ast
import importlib
import inspect
import json
import os
import sys

from nuitka.States import states

states.is_full_compat = False

# isort:start

import textwrap

import nuitka.code_generation.BinaryOperationHelperDefinitions
import nuitka.code_generation.CodeGeneration
import nuitka.code_generation.ComparisonCodes
import nuitka.code_generation.Namify
import nuitka.nodes.CtypesNodes
import nuitka.nodes.NetworkxNodes
import nuitka.nodes.OsSysNodes
import nuitka.nodes.PackageMetadataNodes
import nuitka.nodes.PackageResourceNodes
import nuitka.nodes.SideEffectNodes
import nuitka.nodes.TensorflowNodes
import nuitka.specs.BuiltinBytesOperationSpecs
import nuitka.specs.BuiltinDictOperationSpecs
import nuitka.specs.BuiltinListOperationSpecs
import nuitka.specs.BuiltinStrOperationSpecs
import nuitka.specs.BuiltinTypeOperationSpecs
import nuitka.specs.HardImportSpecs
import nuitka.tree.Building
from nuitka.containers.OrderedDicts import OrderedDict
from nuitka.containers.OrderedSets import OrderedSet
from nuitka.nodes.ExpressionBases import ExpressionBase
from nuitka.nodes.ImportNodes import hard_modules_non_stdlib
from nuitka.nodes.NodeBases import StatementBase
from nuitka.nodes.NodeMetaClasses import (
    NodeCheckMetaClass,
    NodeMetaClassBase,
    getNamedChildParameterName,
)
from nuitka.nodes.shapes.BuiltinTypeShapes import (
    tshape_bool,
    tshape_bytes,
    tshape_dict,
    tshape_frozendict,
    tshape_int,
    tshape_list,
    tshape_none,
    tshape_sentinel,
    tshape_str,
    tshape_tuple,
)
from nuitka.Tracing import tools_logger
from nuitka.utils.FileOperations import (
    getFileContents,
    getFileList,
    getNormalizedPath,
)
from nuitka.utils.Jinja2 import getTemplate

from .Common import (
    formatArgs,
    getLicenseGeneratedCode,
    getMethodVariations,
    getSpecVariation,
    getSpecVersions,
    isCheckOnlyMode,
    parseOptions,
    python2_dict_methods,
    python2_list_methods,
    python2_str_methods,
    python2_type_methods,
    python3_bytes_methods,
    python3_dict_methods,
    python3_list_methods,
    python3_str_methods,
    python3_type_methods,
    traceSpecialization,
    withFileOpenedAndAutoFormattedWithClaim,
    writeLine,
)

# This defines which attribute nodes are to specialize and how
# to do that.
attribute_information = {}

# Which ones have operations implemented.
attribute_shape_operations = {}

# What result shape is known for the operation if used.
attribute_shape_operations_result_types = {}

# What mixing class should be used for the operation if used.
attribute_shape_operations_mixin_classes = {}

# Version specific tests for attributes.
attribute_shape_versions = {}

# Minimum Python3 versions for methods that are not available in all supported
# Python3 versions.
python3_method_version_requirements = {
    "isascii": "python_version >= 0x370",
}

# Argument count specific operation nodes if used.
attribute_shape_variations = {}

# Arguments names differences in spec vs. node
attribute_shape_node_arg_mapping = {}

# Argument names of an operation.
attribute_shape_args = {}

# How to test for argument name presence
attribute_shape_arg_tests = {}

# Some methods are static, but we still do them
attribute_shape_static = {}

# Version specific specs for attributes, if used.
attribute_shape_spec_versions = {}

# Translations for node names.
node_factory_translations = {}


def _getMixinForShape(shape):
    # Return driven for better debugging experience, pylint: disable=too-many-return-statements

    if shape is tshape_str:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionStrShapeExactMixin"
    elif shape is tshape_list:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionListShapeExactMixin"
    elif shape is tshape_tuple:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionTupleShapeExactMixin"
    elif shape is tshape_int:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionIntShapeExactMixin"
    elif shape is tshape_bool:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionBoolShapeExactMixin"
    elif shape is tshape_none:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionNoneShapeExactMixin"
    elif shape is tshape_dict:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionDictShapeExactMixin"
    elif shape is tshape_frozendict:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionFrozendictShapeExactMixin"
    elif shape is tshape_sentinel:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionSentinelShapeExactMixin"
    elif shape is tshape_bytes:
        return "nuitka.nodes.ExpressionShapeMixins.ExpressionBytesShapeExactMixin"
    else:
        assert False, shape


def processTypeShapeAttribute(
    shape_name, spec_module, python2_methods, python3_methods, staticmethod_names=()
):
    for method_name in python2_methods:
        attribute_information.setdefault(method_name, set()).add(shape_name)
        key = method_name, shape_name

        if method_name not in python3_methods:
            attribute_shape_versions[key] = "str is bytes"

        method_variations = getMethodVariations(
            spec_module=spec_module, shape_name=shape_name, method_name=method_name
        )

        attribute_shape_operations[key] = method_variations.present
        attribute_shape_operations_result_types[key] = method_variations.result_shape

        if method_variations.result_shape is not None:
            attribute_shape_operations_mixin_classes[key] = [
                _getMixinForShape(method_variations.result_shape)
            ]

        if method_variations.present:
            attribute_shape_args[key] = tuple(method_variations.arg_names)
            attribute_shape_arg_tests[key] = method_variations.arg_tests
            attribute_shape_static[key] = method_name in staticmethod_names

            if len(method_variations.arg_counts) > 1:
                attribute_shape_variations[key] = method_variations.arg_counts

            if any(
                spec_version.python_criterion is not None
                for spec_version in method_variations.spec_versions
            ):
                attribute_shape_spec_versions[key] = method_variations.spec_versions

            attribute_shape_node_arg_mapping[key] = method_variations.arg_name_mapping

    for method_name in python3_methods:
        attribute_information.setdefault(method_name, set()).add(shape_name)
        key = method_name, shape_name

        if method_name not in python2_methods:
            attribute_shape_versions[key] = python3_method_version_requirements.get(
                method_name, "str is not bytes"
            )

        method_variations = getMethodVariations(
            spec_module=spec_module, shape_name=shape_name, method_name=method_name
        )

        attribute_shape_operations[key] = method_variations.present
        attribute_shape_operations_result_types[key] = method_variations.result_shape

        if method_variations.result_shape is not None:
            attribute_shape_operations_mixin_classes[key] = [
                _getMixinForShape(method_variations.result_shape)
            ]

        if method_variations.present:
            attribute_shape_args[key] = tuple(method_variations.arg_names)
            attribute_shape_arg_tests[key] = method_variations.arg_tests
            attribute_shape_static[key] = method_name in staticmethod_names

            if len(method_variations.arg_counts) > 1:
                attribute_shape_variations[key] = method_variations.arg_counts

            if any(
                spec_version.python_criterion is not None
                for spec_version in method_variations.spec_versions
            ):
                attribute_shape_spec_versions[key] = method_variations.spec_versions

            attribute_shape_node_arg_mapping[key] = method_variations.arg_name_mapping


processTypeShapeAttribute(
    "tshape_dict",
    nuitka.specs.BuiltinDictOperationSpecs,
    python2_dict_methods,
    python3_dict_methods,
    ("fromkeys",),
)


processTypeShapeAttribute(
    "tshape_str",
    nuitka.specs.BuiltinStrOperationSpecs,
    python2_str_methods,
    python3_str_methods,
)

processTypeShapeAttribute(
    "tshape_bytes",
    nuitka.specs.BuiltinBytesOperationSpecs,
    (),
    python3_bytes_methods,
)

processTypeShapeAttribute(
    "tshape_list",
    nuitka.specs.BuiltinListOperationSpecs,
    python2_list_methods,
    python3_list_methods,
)

processTypeShapeAttribute(
    "tshape_type",
    nuitka.specs.BuiltinTypeOperationSpecs,
    python2_type_methods,
    python3_type_methods,
)


attribute_shape_empty = {}

attribute_shape_empty["update", "tshape_dict"] = """\
lambda source_ref: wrapExpressionWithNodeSideEffects(
    new_node=makeConstantRefNode(
        constant=None,
        source_ref=source_ref
    ),
    old_node=dict_arg
)
"""

attribute_shape_empty["fromkeys", "tshape_dict"] = """
lambda source_ref: makeRaiseExceptionReplacementExpression(
    expression=dict_arg,
    exception_type="TypeError",
    exception_value=getDictFromkeysNoArgErrorMessage(),
)
"""


def emitGenerationWarning(emit, doc_string, template_name):
    generate_names = set()

    generate_names.update(attribute_information.keys())
    generate_names.update(
        attribute_name.replace("_", "") for attribute_name in attribute_information
    )

    generate_names.update(sum(attribute_shape_args.values(), ()))

    for spec_descriptions in getSpecVersions(nuitka.specs.HardImportSpecs):
        spec = spec_descriptions[0].spec
        generate_names.update(spec.getArgumentNames())

    ignores = textwrap.fill(
        " ".join(sorted(generate_names)),
        width=90,
        initial_indent="spell-checker: ignore ",
        subsequent_indent="spell-checker: ignore ",
        break_on_hyphens=False,
        break_long_words=False,
        expand_tabs=False,
        replace_whitespace=False,
    )

    emit("""
# We are not avoiding these in generated code at all
# pylint: disable=I0021,line-too-long,too-many-instance-attributes,too-many-lines
# pylint: disable=too-many-arguments,too-many-return-statements,too-many-statements
# pylint: disable=literal-comparison
""")

    if isinstance(template_name, tuple):
        template_desc = "templates %s" % ", ".join(template_name)
    else:
        template_desc = "template %s" % template_name

    emit('''
"""%s

WARNING, this code is GENERATED. Modify the %s instead!

%s
"""

''' % (doc_string, template_desc, ignores))


def formatCallArgs(operation_node_arg_mapping, args, starting=True):
    def mapName(arg):
        if not operation_node_arg_mapping:
            return arg
        else:
            return operation_node_arg_mapping.get(arg, arg)

    def mapValue(arg):
        if arg == "pairs":
            return "makeKeyValuePairExpressionsFromKwArgs(pairs)"
        else:
            return arg

    if args is None:
        result = ""
    else:
        result = ",".join("%s=%s" % (mapName(arg), mapValue(arg)) for arg in args)

    if not starting and result:
        result = "," + result

    return result


def _getPython3OperationName(attribute_name):
    # Some attributes lead to different operations for Python3.
    if attribute_name == "items":
        return "iteritems"
    elif attribute_name == "keys":
        return "iterkeys"
    elif attribute_name == "values":
        return "itervalues"
    else:
        return None


def makeAttributeNodes():
    filename_python = getNormalizedPath("nuitka/nodes/AttributeNodesGenerated.py")

    template = getTemplate(
        package_name=__package__,
        template_subdir="templates_python",
        template_name="AttributeNodeFixed.py.j2",
    )

    with withFileOpenedAndAutoFormattedWithClaim(
        filename_python,
        ignore_errors=True,
        claim=getLicenseGeneratedCode(),
    ) as output_python:

        def emit(*args):
            writeLine(output_python, *args)

        emitGenerationWarning(emit, "Specialized attribute nodes", template.name)

        emit("from .AttributeLookupNodes import ExpressionAttributeLookupFixedBase")
        emit("from nuitka.specs.BuiltinParameterSpecs import extractBuiltinArgs")

        emit("from nuitka.nodes.ConstantRefNodes import makeConstantRefNode")
        emit("""\
from nuitka.nodes.NodeMakingHelpers import (
    wrapExpressionWithNodeSideEffects,
    makeRaiseExceptionReplacementExpression
)
            """)

        emit(
            "from nuitka.nodes.KeyValuePairNodes import makeKeyValuePairExpressionsFromKwArgs"
        )

        emit("from nuitka.nodes.AttributeNodes import makeExpressionAttributeLookup")

        emit(
            "from nuitka.PythonVersions import getDictFromkeysNoArgErrorMessage, python_version"
        )

        # TODO: Maybe generate its effect instead of using a base class.
        emit("from .NodeBases import SideEffectsFromChildrenMixin")

        emit("attribute_classes = {}")
        emit("attribute_typed_classes = set()")

        for attribute_name, shape_names in sorted(attribute_information.items()):
            code = template.render(
                attribute_name=attribute_name,
                python3_operation_name=_getPython3OperationName(attribute_name),
                shape_names=shape_names,
                attribute_shape_versions=attribute_shape_versions,
                attribute_shape_operations=attribute_shape_operations,
                attribute_shape_variations=attribute_shape_variations,
                attribute_shape_node_arg_mapping=attribute_shape_node_arg_mapping,
                attribute_shape_args=attribute_shape_args,
                attribute_shape_arg_tests=attribute_shape_arg_tests,
                attribute_shape_empty=attribute_shape_empty,
                attribute_shape_static=attribute_shape_static,
                attribute_shape_spec_versions=attribute_shape_spec_versions,
                getSpecVariation=getSpecVariation,
                formatArgs=formatArgs,
                formatCallArgs=formatCallArgs,
                translateNodeClassName=translateNodeClassName,
                reversed=reversed,
                str=str,
                name=template.name,
            )

            emit(code)


def makeBuiltinOperationNodes():
    filename_python = getNormalizedPath(
        "nuitka/nodes/BuiltinOperationNodeBasesGenerated.py"
    )

    template = getTemplate(
        package_name=__package__,
        template_subdir="templates_python",
        template_name="BuiltinOperationNodeBases.py.j2",
    )

    with withFileOpenedAndAutoFormattedWithClaim(
        filename_python,
        ignore_errors=True,
        claim=getLicenseGeneratedCode(),
    ) as output_python:

        def emit(*args):
            writeLine(output_python, *args)

        emitGenerationWarning(
            emit, "Specialized built-in operation base nodes", template.name
        )

        for attribute_name, shape_names in sorted(attribute_information.items()):
            attribute_name_class = attribute_name.replace("_", "").title()

            code = template.render(
                attribute_name=attribute_name,
                attribute_name_class=attribute_name_class,
                python3_operation_name=_getPython3OperationName(attribute_name),
                shape_names=shape_names,
                attribute_shape_versions=attribute_shape_versions,
                attribute_shape_operations=attribute_shape_operations,
                attribute_shape_variations=attribute_shape_variations,
                attribute_shape_node_arg_mapping=attribute_shape_node_arg_mapping,
                attribute_shape_args=attribute_shape_args,
                attribute_shape_arg_tests=attribute_shape_arg_tests,
                attribute_shape_empty=attribute_shape_empty,
                attribute_shape_static=attribute_shape_static,
                attribute_shape_operations_mixin_classes=attribute_shape_operations_mixin_classes,
                formatArgs=formatArgs,
                formatCallArgs=formatCallArgs,
                addChildrenMixin=addChildrenMixin,
                reversed=reversed,
                str=str,
                repr=repr,
                name=template.name,
            )

            emit(code)


def adaptModuleName(value):
    if value == "importlib_metadata":
        return "importlib_metadata_backport"

    if value == "importlib_resources":
        return "importlib_resources_backport"

    return value


def makeTitleCased(value):
    return "".join(s.title() for s in value.split("_")).replace(".", "")


def makeCodeCased(value):
    return value.replace(".", "_")


def getCallModuleName(module_name, function_name):
    # return driven, pylint: disable=too-many-return-statements

    if module_name in ("pkg_resources", "importlib.metadata", "importlib_metadata"):
        if function_name in ("resource_stream", "resource_string"):
            return "PackageResourceNodes"

        return "PackageMetadataNodes"
    if module_name in ("pkgutil", "importlib.resources", "importlib_resources"):
        return "PackageResourceNodes"
    if module_name in ("os", "sys", "os.path"):
        return "OsSysNodes"
    if module_name == "ctypes":
        return "CtypesNodes"
    if module_name == "builtins":
        if function_name == "open":
            return "BuiltinOpenNodes"
        if function_name in ("sorted", "reversed"):
            return "BuiltinIteratorNodes"
        if function_name == "print":
            return "PrintNodes"
        if function_name == "memoryview":
            return "BuiltinTypeNodes"

    if module_name == "tensorflow":
        return "TensorflowNodes"

    if module_name.startswith("networkx"):
        return "NetworkxNodes"

    assert False, (module_name, function_name)


def translateNodeClassName(node_class_name):
    return node_factory_translations.get(node_class_name, node_class_name)


def makeMixinName(
    is_expression,
    is_statement,
    named_children,
    named_children_types,
    named_children_checkers,
    auto_compute_handling,
    node_attributes,
):
    def _addType(name):
        if name in named_children_types:
            if (
                named_children_types[name] == "optional"
                and named_children_checkers.get(name) == "convertNoneConstantToNone"
            ):
                return ""

            return "_" + named_children_types[name]
        else:
            return ""

    def _addChecker(name):
        if name in named_children_checkers:
            if named_children_checkers[name] == "convertNoneConstantToNone":
                return "_auto_none"
            if named_children_checkers[name] == "convertEmptyStrConstantToNone":
                return "_auto_none_empty_str"
            if named_children_checkers[name] == "checkStatementsSequenceOrNone":
                return "_statements_or_none"
            if named_children_checkers[name] == "checkStatementsSequence":
                return "_statements"
            else:
                assert False, named_children_checkers[name]
        else:
            return ""

    mixin_name = "".join(
        makeTitleCased(named_child + _addType(named_child) + _addChecker(named_child))
        for named_child in named_children
    )

    mixin_name += (
        "_".join(sorted(auto_compute_handling))
        .title()
        .replace("_", "")
        .replace(":", "")
    )

    mixin_name += "_".join(sorted(node_attributes)).title().replace("_", "")

    if len(named_children) == 0:
        mixin_name = "NoChildHaving" + mixin_name + "Mixin"
    elif len(named_children) == 1:
        mixin_name = "ChildHaving" + mixin_name + "Mixin"
    else:
        mixin_name = "ChildrenHaving" + mixin_name + "Mixin"

    if is_statement:
        mixin_name = "Statement" + mixin_name
    elif is_expression:
        pass
    else:
        mixin_name = "Module" + mixin_name

    return mixin_name


children_mixins = []

children_mixins_intentions = {}

children_mixins_intention_classes = {}

children_mixins_not_done = set()

children_mixing_setters_needed = {}


def addChildrenMixin(
    is_expression,
    is_statement,
    intended_for,
    named_children,
    named_children_types,
    named_children_checkers,
    auto_compute_handling=(),
    node_attributes=(),
):
    assert type(is_statement) is bool

    children_mixins.append(
        (
            is_expression,
            is_statement,
            named_children,
            named_children_types,
            named_children_checkers,
            auto_compute_handling,
            node_attributes,
        )
    )

    mixin_name = makeMixinName(
        is_expression,
        is_statement,
        named_children,
        named_children_types,
        named_children_checkers,
        auto_compute_handling,
        node_attributes,
    )

    if intended_for is not None:
        if mixin_name not in children_mixins_intentions:
            children_mixins_intentions[mixin_name] = []
        if intended_for not in children_mixins_intentions[mixin_name]:
            children_mixins_intentions[mixin_name].append(intended_for)

    for named_child in named_children_types:
        assert named_child in named_children, (mixin_name, named_children_types)

    for named_child, named_child_checker in named_children_checkers.items():
        if named_child_checker == "convertNoneConstantToNone":
            assert named_children_types[named_child] == "optional"

    return mixin_name


def _parseNamedChildrenSpec(named_children):
    new_named_children = []

    setters_needed = set()
    named_children_types = {}
    named_children_checkers = {}

    for named_child_spec in named_children:
        if "|" in named_child_spec:
            named_child, named_child_properties = named_child_spec.split("|", 1)

            for named_child_property in named_child_properties.split("+"):
                if named_child_property == "setter":
                    setters_needed.add(named_child)
                elif named_child_property == "tuple":
                    named_children_types[named_child] = "tuple"
                elif named_child_property == "auto_none":
                    named_children_types[named_child] = "optional"
                    named_children_checkers[named_child] = "convertNoneConstantToNone"
                elif named_child_property == "auto_none_empty_str":
                    named_children_types[named_child] = "optional"
                    named_children_checkers[named_child] = (
                        "convertEmptyStrConstantToNone"
                    )
                elif named_child_property == "statements_or_none":
                    named_children_types[named_child] = "optional"
                    named_children_checkers[named_child] = (
                        "checkStatementsSequenceOrNone"
                    )
                elif named_child_property == "statements":
                    named_children_checkers[named_child] = "checkStatementsSequence"
                elif named_child_property == "optional":
                    named_children_types[named_child] = "optional"
                else:
                    assert False, named_child_property
        else:
            named_child = named_child_spec

        new_named_children.append(named_child)

    return (
        new_named_children,
        named_children_types,
        named_children_checkers,
        setters_needed,
    )


def _addFromNode(node_class):
    named_children = getattr(node_class, "named_children", ())

    if hasattr(node_class, "auto_compute_handling"):
        auto_compute_handling = frozenset(node_class.auto_compute_handling.split(","))
    else:
        auto_compute_handling = ()

    node_attributes = getattr(node_class, "node_attributes", ())

    if not named_children and not auto_compute_handling and not node_attributes:
        return

    (
        new_named_children,
        named_children_types,
        named_children_checkers,
        setters_needed,
    ) = _parseNamedChildrenSpec(named_children)

    is_expression = issubclass(node_class, ExpressionBase)
    is_statement = issubclass(node_class, StatementBase)

    mixin_name = makeMixinName(
        is_expression,
        is_statement,
        tuple(new_named_children),
        named_children_types,
        named_children_checkers,
        auto_compute_handling,
        node_attributes,
    )

    if mixin_name not in children_mixing_setters_needed:
        children_mixing_setters_needed[mixin_name] = set()
    children_mixing_setters_needed[mixin_name].update(setters_needed)

    mixin_class_names = (mixin_name, "_" + mixin_name)

    has_direct_mixin = any(
        base.__name__ in mixin_class_names for base in node_class.__bases__
    )
    has_inherited_mixin = any(
        base.__name__ in mixin_class_names
        for direct_base in node_class.__bases__
        if direct_base.__name__ not in mixin_class_names
        for base in direct_base.__mro__
    )

    if not has_direct_mixin and not has_inherited_mixin:
        print("Not done", node_class.__name__, named_children, mixin_name)

    assert not (
        (
            "named_children" in node_class.__dict__
            or "auto_compute_handling" in node_class.__dict__
            or "node_attributes" in node_class.__dict__
        )
        and has_inherited_mixin
        and not has_direct_mixin
    ), (
        node_class,
        mixin_name,
    )

    intended_for = (
        node_class.__name__ if has_direct_mixin or not has_inherited_mixin else None
    )

    if intended_for is not None:
        assert (
            intended_for not in children_mixins_intention_classes
            or children_mixins_intention_classes[intended_for] is node_class
        ), (intended_for, children_mixins_intention_classes[intended_for], node_class)
        children_mixins_intention_classes[intended_for] = node_class

        if not has_direct_mixin and not has_inherited_mixin:
            children_mixins_not_done.add(intended_for)

    addChildrenMixin(
        is_expression,
        is_statement,
        intended_for,
        tuple(new_named_children),
        named_children_types,
        named_children_checkers,
        auto_compute_handling,
        node_attributes,
    )


def _iterAbstractNodeClasses(concrete_node_classes):
    seen = set()
    pending = list(NodeMetaClassBase.__subclasses__())

    while pending:
        node_class = pending.pop()

        if node_class in seen:
            continue
        seen.add(node_class)

        pending.extend(node_class.__subclasses__())

        if (
            node_class not in concrete_node_classes
            and not node_class.__module__.endswith("Generated")
        ):
            yield node_class


def addFromNodes():
    concrete_node_classes = OrderedSet(NodeCheckMetaClass.kinds.values())

    for node_class in concrete_node_classes:
        if hasattr(sys.modules[node_class.__module__], "make" + node_class.__name__):
            node_factory_translations[node_class.__name__] = (
                "make" + node_class.__name__
            )

        _addFromNode(node_class)

    for node_class in sorted(
        _iterAbstractNodeClasses(concrete_node_classes),
        key=lambda cls: (cls.__module__, cls.__name__),
    ):
        _addFromNode(node_class)

    # Fake factories:
    node_factory_translations["ExpressionImportlibMetadataMetadataCall"] = (
        "makeExpressionImportlibMetadataMetadataCall"
    )
    node_factory_translations["ExpressionImportlibMetadataBackportMetadataCall"] = (
        "makeExpressionImportlibMetadataBackportMetadataCall"
    )
    node_factory_translations["ExpressionBuiltinsOpenCall"] = (
        "makeExpressionBuiltinsOpenCall"
    )
    node_factory_translations["ExpressionSysExitCall"] = "makeExpressionSysExitCall"


addFromNodes()


def makeValueTraceMergeNodes():
    filename_python = getNormalizedPath(
        "nuitka/optimizations/value_traces/ValueTracesGenerated.py"
    )

    template = getTemplate(
        package_name=__package__,
        template_subdir="templates_python",
        template_name="ValueTraceMerge.py.j2",
    )

    with withFileOpenedAndAutoFormattedWithClaim(
        filename_python,
        ignore_errors=False,
        claim=getLicenseGeneratedCode(),
    ) as output_python:

        def emit(*args):
            writeLine(output_python, *args)

        emitGenerationWarning(emit, "Value trace merge classes", template.name)
        emit("# pylint: disable=too-many-branches")
        emit("""
from nuitka.Constants import compareConstants
from nuitka.nodes.shapes.ControlFlowDescriptions import ControlFlowDescriptionFullEscape
from nuitka.nodes.shapes.StandardShapes import tshape_unknown
from nuitka.utils.InstanceCounters import counted_init

from .ValueTracesStatic import (
    MustHaveValueQueryContext,
    ValueTraceMergeBase,
    ValueTraceMergeMethodsMixin,
)
""")

        for trace_count in range(2, 7):
            emit(
                template.render(
                    trace_count=trace_count,
                    traces=["trace%d" % index for index in range(1, trace_count + 1)],
                )
            )


def _getGeneratedMixinBaseClass(
    is_statement,
    is_compute_final,
    is_compute_final_children,
    is_compute_expression_operation,
    node_attributes,
    raise_mode,
    awaited_constant_attributes,
):
    if is_statement:
        return "StatementBase"
    elif (
        is_compute_final
        or is_compute_final_children
        or is_compute_expression_operation
        or node_attributes
        or raise_mode in ("no_raise", "raise")
        or awaited_constant_attributes
    ):
        return "ExpressionBase"
    else:
        return "object"


def _makeGeneratedAliasName(node_class_name, uses_base_class):
    if uses_base_class:
        if node_class_name.endswith("Base"):
            return "%sGeneratedBase" % node_class_name
        else:
            return "%sBase" % node_class_name
    else:
        return "Children%sMixin" % node_class_name


def _parseNodeModuleAst(filename, ast_cache):
    if filename not in ast_cache:
        ast_cache[filename] = ast.parse(getFileContents(filename, mode="rb"), filename)

    return ast_cache[filename]


def _getClassBaseNamesFromAst(tree, node_class):
    matches = [
        node
        for node in ast.walk(tree)
        if type(node) is ast.ClassDef and node.name == node_class.__name__
    ]
    assert matches, node_class.__name__

    if len(matches) == 1:
        class_def = matches[0]
    else:
        source_lineno = inspect.getsourcelines(node_class)[1]
        for node in matches:
            if node.lineno == source_lineno:
                class_def = node
                break
        else:
            assert False, (node_class.__name__, source_lineno)

    return tuple(base.id for base in class_def.bases if type(base) is ast.Name)


def _findRawGeneratedMixinImports(raw_mixin_names, ast_cache):
    generated_modules = (
        "ChildrenHavingMixins",
        "ExpressionBasesGenerated",
        "StatementBasesGenerated",
    )

    problems = []

    for filename in getFileList(
        getNormalizedPath("nuitka/nodes"),
        only_suffixes=".py",
        ignore_filenames=("ChildrenHavingMixins.py",),
        ignore_suffixes=("Generated.py", "Commercial.py"),
    ):
        tree = _parseNodeModuleAst(filename, ast_cache)

        for node in ast.walk(tree):
            if type(node) is ast.ImportFrom and node.module is not None:
                module_tail = node.module.rsplit(".", 1)[-1]
                if module_tail in generated_modules:
                    for alias in node.names:
                        if alias.name in raw_mixin_names:
                            problems.append(
                                "%s: Imports raw generated mixin '%s' from '%s'."
                                % (filename, alias.name, module_tail)
                            )

    return problems


def _checkChildrenHavingMixinUsage(expected_aliases, raw_mixin_names):
    ast_cache = {}
    problems = []

    for node_class, expected_alias_name in expected_aliases:
        filename = getNormalizedPath(os.path.relpath(inspect.getsourcefile(node_class)))
        tree = _parseNodeModuleAst(filename, ast_cache)
        base_names = _getClassBaseNamesFromAst(tree, node_class)

        if expected_alias_name not in base_names:
            if node_class.__name__ in children_mixins_not_done:
                problems.append(
                    "%s: Class '%s' does not yet inherit generated '%s'."
                    % (filename, node_class.__name__, expected_alias_name)
                )
            else:
                problems.append(
                    "%s: Class '%s' inherits %s instead of its generated '%s'."
                    % (
                        filename,
                        node_class.__name__,
                        ", ".join("'%s'" % name for name in base_names),
                        expected_alias_name,
                    )
                )

    problems.extend(_findRawGeneratedMixinImports(raw_mixin_names, ast_cache))

    if problems:
        for problem in problems:
            tools_logger.warning(problem)

        if isCheckOnlyMode():
            return tools_logger.sysexit(
                "Error, generated mixin alias usage check failed with %d issue(s)."
                % len(problems)
            )


def makeChildrenHavingMixinNodes():
    # Complex stuff with many details due to 2 files and modes,
    # pylint: disable=too-many-locals,too-many-statements

    filename_python = getNormalizedPath("nuitka/nodes/ChildrenHavingMixins.py")
    filename_python2 = getNormalizedPath("nuitka/nodes/ExpressionBasesGenerated.py")
    filename_python3 = getNormalizedPath("nuitka/nodes/StatementBasesGenerated.py")

    template = getTemplate(
        package_name=__package__,
        template_subdir="templates_python",
        template_name="ChildrenHavingMixin.py.j2",
    )

    mixins_done = set()
    expected_aliases = []
    raw_mixin_names = set()

    with withFileOpenedAndAutoFormattedWithClaim(
        filename_python,
        ignore_errors=False,
        claim=getLicenseGeneratedCode(),
    ) as output_python, withFileOpenedAndAutoFormattedWithClaim(
        filename_python2,
        ignore_errors=False,
        claim=getLicenseGeneratedCode(),
    ) as output_python2, withFileOpenedAndAutoFormattedWithClaim(
        filename_python3,
        ignore_errors=False,
        claim=getLicenseGeneratedCode(),
    ) as output_python3:

        def emit1(*args):
            writeLine(output_python, *args)

        def emit2(*args):
            writeLine(output_python2, *args)

        def emit3(*args):
            writeLine(output_python3, *args)

        def emit(*args):
            emit1(*args)
            emit2(*args)
            emit3(*args)

        emitGenerationWarning(emit1, "Children having mixins", template.name)
        emitGenerationWarning(emit2, "Children having expression bases", template.name)
        emitGenerationWarning(emit3, "Children having statement bases", template.name)

        emit("# Loop unrolling over child names, pylint: disable=too-many-branches")

        emit1("""
from .Checkers import (
    checkStatementsSequenceOrNone,
    convertNoneConstantToNone,
    convertEmptyStrConstantToNone
)
""")

        emit2("""
from .Checkers import (
    convertNoneConstantToNone
)
""")

        emit3("""
from .Checkers import (
    checkStatementsSequenceOrNone, \
    checkStatementsSequence,
    convertNoneConstantToNone
)
""")

        for (
            is_expression,
            is_statement,
            named_children,
            named_children_types,
            named_children_checkers,
            auto_compute_handling,
            node_attributes,
        ) in sorted(
            children_mixins,
            key=lambda x: (
                x[0],
                x[1],
                x[2],
                sorted(x[3].items()),
                sorted(x[4].items()),
                sorted(x[5]),
                x[6],
            ),
        ):
            mixin_name = makeMixinName(
                is_expression,
                is_statement,
                named_children,
                named_children_types,
                named_children_checkers,
                auto_compute_handling,
                node_attributes,
            )

            if mixin_name in mixins_done:
                continue

            intended_for = sorted(children_mixins_intentions.get(mixin_name, ()))

            auto_compute_handling_set = set(auto_compute_handling)

            def pop(name):
                # only used inside of the loop, pylint: disable=cell-var-from-loop
                result = name in auto_compute_handling_set
                auto_compute_handling_set.discard(name)

                return result

            is_compute_final = pop("final")

            is_compute_final_children = pop("final_children")

            is_compute_no_raise = pop("no_raise")
            is_compute_raise = pop("raise")
            is_compute_raise_operation = pop("raise_operation")
            assert (
                is_compute_no_raise + is_compute_raise + is_compute_raise_operation < 2
            )

            if is_compute_raise:
                raise_mode = "raise"
            elif is_compute_no_raise:
                raise_mode = "no_raise"
            elif is_compute_raise_operation:
                raise_mode = "raise_operation"
            else:
                raise_mode = None

            is_compute_operation = pop("operation")
            is_compute_statement = is_compute_operation and is_statement
            is_compute_expression_operation = is_compute_operation and is_expression
            has_post_node_init = pop("post_init")

            awaited_constant_attributes = OrderedSet(
                value.split(":", 1)[1]
                for value in auto_compute_handling_set
                if value.startswith("wait_constant:")
            )

            auto_compute_handling_set -= {
                "wait_constant:%s" % value for value in awaited_constant_attributes
            }

            assert not auto_compute_handling_set, auto_compute_handling_set

            leading_normals = []

            for named_child in named_children:
                if named_children_types.get(named_child) in ("tuple", "optional"):
                    break

                leading_normals.append(named_child)

            optional_children = [
                named_child
                for named_child in named_children
                if named_children_types.get(named_child) == "optional"
            ]

            single_optional = (
                optional_children[0] if len(optional_children) == 1 else None
            )

            base_class = _getGeneratedMixinBaseClass(
                is_statement=is_statement,
                is_compute_final=is_compute_final,
                is_compute_final_children=is_compute_final_children,
                is_compute_expression_operation=is_compute_expression_operation,
                node_attributes=node_attributes,
                raise_mode=raise_mode,
                awaited_constant_attributes=awaited_constant_attributes,
            )

            uses_base_class = base_class in ("ExpressionBase", "StatementBase")
            mixin_class_name = "_" + mixin_name if uses_base_class else mixin_name
            alias_names = tuple(
                _makeGeneratedAliasName(node_class_name, uses_base_class)
                for node_class_name in intended_for
            )

            raw_mixin_names.add(mixin_class_name)

            for node_class_name, alias_name in zip(intended_for, alias_names):
                expected_aliases.append(
                    (children_mixins_intention_classes[node_class_name], alias_name)
                )

            code = template.render(
                name=template.name,
                is_expression=is_expression,
                is_statement=is_statement,
                base_class=base_class,
                mixin_class_name=mixin_class_name,
                init_args_spec=tuple(
                    (named_child, getNamedChildParameterName(named_child))
                    for named_child in named_children
                ),
                named_children=named_children,
                named_children_types=named_children_types,
                leading_normals=leading_normals,
                single_optional=single_optional,
                named_children_checkers=named_children_checkers,
                children_mixing_setters_needed=sorted(
                    children_mixing_setters_needed.get(mixin_name, ())
                ),
                alias_names=alias_names,
                is_compute_final=is_compute_final,
                is_compute_final_children=is_compute_final_children,
                raise_mode=raise_mode,
                is_compute_statement=is_compute_statement,
                is_compute_expression_operation=is_compute_expression_operation,
                awaited_constant_attributes=awaited_constant_attributes,
                has_post_node_init=has_post_node_init,
                node_attributes=node_attributes,
                len=len,
            )

            if is_statement:
                emit3(code)
            elif auto_compute_handling or node_attributes:
                emit2(code)
            else:
                emit1(code)

            mixins_done.add(mixin_name)

    _checkChildrenHavingMixinUsage(expected_aliases, raw_mixin_names)


def makeHardImportNodes():
    # Too many details, pylint: disable=too-many-branches,too-many-locals,too-many-statements

    filename_python = getNormalizedPath("nuitka/nodes/HardImportNodesGenerated.py")

    template_ref_node = getTemplate(
        package_name=__package__,
        template_subdir="templates_python",
        template_name="HardImportReferenceNode.py.j2",
    )

    template_call_node = getTemplate(
        package_name=__package__,
        template_subdir="templates_python",
        template_name="HardImportCallNode.py.j2",
    )

    with withFileOpenedAndAutoFormattedWithClaim(
        filename_python,
        ignore_errors=True,
        claim=getLicenseGeneratedCode(),
    ) as output_python:

        def emit(*args):
            writeLine(output_python, *args)

        emitGenerationWarning(
            emit,
            "Hard import nodes",
            (template_ref_node.name, template_call_node.name),
        )

        emit("""
from nuitka.nodes.HardImportNodes import addHardImportNodeClass, addBuiltinRefNode

""")

        for spec_descriptions in getSpecVersions(nuitka.specs.HardImportSpecs):
            spec = spec_descriptions[0].spec

            named_children_checkers = OrderedDict()

            if "." in spec.name:
                module_name, function_name = spec.name.rsplit(".", 1)
            else:
                module_name = "builtins"
                function_name = spec.name
            module_name_title = makeTitleCased(adaptModuleName(module_name))
            function_name_title = makeTitleCased(function_name)

            for spec_desc in spec_descriptions:
                call_node_module_name = getCallModuleName(module_name, function_name)
                loaded_module = importlib.import_module(
                    "nuitka.nodes." + call_node_module_name
                )

                call_node_name = "Expression%s%s%sCall" % (
                    module_name_title,
                    function_name_title,
                    spec_desc.suffix,
                )
                factory_name = "make" + call_node_name
                if hasattr(loaded_module, factory_name):
                    node_factory_translations[call_node_name] = factory_name

            code = template_ref_node.render(
                name=template_ref_node.name,
                parameter_names_count=len(spec.getParameterNames()),
                function_name=function_name,
                function_name_title=function_name_title,
                function_name_code=makeCodeCased(function_name),
                module_name=module_name,
                module_name_code=makeCodeCased(adaptModuleName(module_name)),
                module_name_title=module_name_title,
                call_node_module_name=getCallModuleName(module_name, function_name),
                translateNodeClassName=translateNodeClassName,
                is_stdlib=module_name not in hard_modules_non_stdlib,
                specs=spec_descriptions,
            )

            emit(code)

            for spec_desc in spec_descriptions:
                spec = spec_desc.spec

                variations = spec.getVariations()
                if variations is None:
                    variations = (None,)

                for variation in variations:
                    if variation is None:
                        variation_suffix = ""
                        parameter_names = spec.getParameterNames2()
                        argument_names = spec.getArgumentNames()
                    else:
                        variation_suffix = str(variation)
                        parameter_names = spec.getParameterNames2()[:variation]
                        argument_names = spec.getArgumentNames()[:variation]

                    init_args_spec = tuple(
                        (arg_name, getNamedChildParameterName(arg_name))
                        for arg_name in parameter_names
                    )

                    named_children_types = {}
                    if spec.name == "pkg_resources.require":
                        named_children_types["requirements"] = "tuple"

                    if spec.getDefaultCount():
                        for optional_name in spec.getArgumentNames()[
                            -spec.getDefaultCount() :
                        ]:
                            if optional_name in parameter_names:
                                assert optional_name not in named_children_types
                                named_children_types[optional_name] = "optional"

                    if (
                        spec.getStarListArgumentName()
                        and spec.getStarListArgumentName() in parameter_names
                    ):
                        named_children_types[spec.getStarListArgumentName()] = "tuple"

                    if (
                        spec.getStarDictArgumentName()
                        and spec.getStarDictArgumentName() in parameter_names
                    ):
                        named_children_types[spec.getStarDictArgumentName()] = "tuple"

                    for kw_only_name in spec.getKwOnlyParameterNames():
                        if kw_only_name in parameter_names:
                            assert kw_only_name not in named_children_types
                            named_children_types[kw_only_name] = "optional"

                    if parameter_names:
                        mixin_name = addChildrenMixin(
                            True,
                            False,
                            None,
                            parameter_names,
                            named_children_types,
                            named_children_checkers,
                        )
                    else:
                        mixin_name = None

                    extra_mixins = []

                    result_shape = spec.getTypeShape()
                    if result_shape is not None:
                        extra_mixins.append(_getMixinForShape(result_shape))

                    code = template_call_node.render(
                        init_args_spec=init_args_spec,
                        name=template_call_node.name,
                        mixin_name=mixin_name,
                        suffix=spec_desc.suffix,
                        variation_suffix=variation_suffix,
                        python_criterion=spec_desc.python_criterion,
                        extra_mixins=extra_mixins,
                        parameter_names_count=len(parameter_names),
                        named_children=parameter_names,
                        named_children_types=named_children_types,
                        argument_names=argument_names,
                        star_list_argument_name=spec.getStarListArgumentName(),
                        star_dict_argument_name=spec.getStarDictArgumentName(),
                        function_name=function_name,
                        function_name_title=function_name_title,
                        function_name_code=makeCodeCased(function_name),
                        module_name=module_name,
                        is_stdlib_module=module_name
                        in (
                            "builtins",
                            "os",
                            "os.path",
                            "pkgutil",
                            "ctypes",
                            "importlib.metadata",
                            "importlib.resources",
                        ),
                        module_name_code=makeCodeCased(adaptModuleName(module_name)),
                        module_name_title=module_name_title,
                        call_node_module_name=getCallModuleName(
                            module_name, function_name
                        ),
                        spec_name=spec_desc.spec_name,
                        python_version_spec=spec_desc.python_version_spec,
                    )

                    emit(code)


_package_config_schema_keywords = (
    "$ref",
    "additionalProperties",
    "anyOf",
    "description",
    "enum",
    "items",
    "minItems",
    "minLength",
    "minProperties",
    "oneOf",
    "pattern",
    "properties",
    "propertyNames",
    "required",
    "type",
    "uniqueItems",
)

_package_config_node_kinds = {
    "string": "scalar",
    "enum": "scalar",
    "list": "list",
    "mapping": "mapping",
    "object": "mapping",
}


def _mergePackageConfigShapes(shapes):
    result = []
    enum_values = []
    has_string = False

    for shape in shapes:
        if shape[0] == "string":
            has_string = True
        elif shape[0] == "enum":
            enum_values.extend(value for value in shape[1] if value not in enum_values)
        elif any(
            _package_config_node_kinds[other[0]] == _package_config_node_kinds[shape[0]]
            for other in result
        ):
            return tools_logger.sysexit(
                "Error, package configuration schema alternatives %r cannot be told apart by their YAML node kind."
                % (shapes,)
            )
        else:
            result.append(shape)

    if has_string:
        result.insert(0, ("string",))
    elif enum_values:
        result.insert(0, ("enum", tuple(enum_values)))

    if len(result) == 1:
        return result[0]

    return ("choice", tuple(result))


def _makePackageConfigTypeShape(node, definitions):
    node_type = node.get("type")

    if node_type == "string":
        return ("enum", tuple(node["enum"])) if "enum" in node else ("string",)

    if node_type == "array":
        return ("list", _makePackageConfigShape(node["items"], definitions))

    if node_type != "object":
        return tools_logger.sysexit(
            "Error, package configuration schema type %r is not supported by the parser generation."
            % node_type
        )

    if "properties" not in node:
        return (
            "mapping",
            _makePackageConfigShape(node["additionalProperties"], definitions),
        )

    if node.get("additionalProperties") is not False:
        return tools_logger.sysexit(
            "Error, package configuration schema objects with properties must not allow additional ones."
        )

    return (
        "object",
        OrderedDict(
            (key, _makePackageConfigShape(value, definitions))
            for key, value in node["properties"].items()
        ),
    )


def _makePackageConfigShape(node, definitions):
    for keyword in node:
        if keyword not in _package_config_schema_keywords:
            return tools_logger.sysexit(
                "Error, package configuration schema keyword '%s' is not supported by the parser generation."
                % keyword
            )

    if "$ref" in node:
        return _makePackageConfigShape(
            definitions[node["$ref"].rsplit("/", 1)[-1]], definitions
        )

    alternatives = node.get("anyOf", node.get("oneOf"))

    if alternatives is not None:
        return _mergePackageConfigShapes(
            [
                _makePackageConfigShape(alternative, definitions)
                for alternative in alternatives
            ]
        )

    return _makePackageConfigTypeShape(node, definitions)


def _formatTuple(elements):
    if len(elements) == 1:
        return "(%s,)" % elements[0]

    return "(%s)" % ", ".join(elements)


def _formatPackageConfigShape(shape):
    if shape[0] == "object":
        return '("object", {%s})' % ", ".join(
            "%s: %s" % (json.dumps(key), _formatPackageConfigShape(value))
            for key, value in shape[1].items()
        )

    if shape[0] in ("list", "mapping"):
        return '("%s", %s)' % (shape[0], _formatPackageConfigShape(shape[1]))

    if shape[0] == "choice":
        return '("choice", %s)' % _formatTuple(
            [_formatPackageConfigShape(alternative) for alternative in shape[1]]
        )

    if shape[0] == "enum":
        return '("enum", %s)' % _formatTuple([json.dumps(value) for value in shape[1]])

    assert shape == ("string",), shape
    return '("string",)'


def makePackageConfigSchemaShapes():
    filename_python = getNormalizedPath(
        "nuitka/package_config/PackageConfigSchemaGenerated.py"
    )

    schema = json.loads(
        getFileContents(
            getNormalizedPath("nuitka/package_config/nuitka-package-config-schema.json")
        )
    )

    entry_shape = _makePackageConfigShape(schema["items"], schema["definitions"])

    with withFileOpenedAndAutoFormattedWithClaim(
        filename_python,
        ignore_errors=False,
        claim=getLicenseGeneratedCode(),
    ) as output_python:

        def emit(*args):
            writeLine(output_python, *args)

        emit('''
"""Shapes of Nuitka package configuration entries, from its JSON schema.

WARNING, this code is GENERATED. Modify nuitka-package-config-schema.json instead!
"""
''')
        emit("package_config_entry_shape = %s" % _formatPackageConfigShape(entry_shape))


def main():
    parseOptions()

    traceSpecialization("Code generation of Nuitka for specializing Python code.")
    traceSpecialization("Make hard import nodes...")
    makeHardImportNodes()
    traceSpecialization("Make attribute nodes...")
    makeAttributeNodes()
    traceSpecialization("Make builtin operation nodes...")
    makeBuiltinOperationNodes()
    traceSpecialization("Make children having mixin nodes...")
    makeChildrenHavingMixinNodes()
    traceSpecialization("Make value trace merge classes...")
    makeValueTraceMergeNodes()
    traceSpecialization("Make package configuration schema shapes...")
    makePackageConfigSchemaShapes()
    traceSpecialization("OK.")


if __name__ == "__main__":
    main()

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
