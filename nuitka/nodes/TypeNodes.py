#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""The type nodes.

These ones deal with types and they are great for optimization. We need to know
them, their relationship or check for them in re-formulations.

"""

from nuitka.__past__ import GenericAlias
from nuitka.Builtins import builtin_names
from nuitka.options.Experimental import isExperimental
from nuitka.PythonVersions import python_version

from .BuiltinRefNodes import (
    ExpressionBuiltinAnonymousRef,
    ExpressionBuiltinRef,
    makeExpressionBuiltinRef,
)
from .ChildrenHavingMixins import (
    ChildrenExpressionBuiltinIsinstanceMixin,
    ChildrenExpressionBuiltinIssubclassMixin,
    ChildrenExpressionBuiltinSuper0Mixin,
    ChildrenExpressionBuiltinSuper1Mixin,
    ChildrenExpressionBuiltinSuper2Mixin,
    ChildrenExpressionTypeAliasMixin,
    ChildrenExpressionTypeCheckMappingBaseMixin,
    ChildrenExpressionTypeCheckMixin,
    ChildrenExpressionTypeMakeGenericMixin,
)
from .ExpressionBases import (
    ExpressionBase,
    ExpressionBuiltinSingleArgBase,
    ExpressionNoSideEffectsMixin,
)
from .ExpressionBasesGenerated import (
    ExpressionCallSuper0Base,
    ExpressionParameterSpecificationSince313Base,
    ExpressionSubtypeCheckBase,
    ExpressionTypeVariableBefore313Base,
    ExpressionTypeVariableSince313Base,
    ExpressionTypeVariableTupleSince313Base,
)
from .ExpressionShapeMixins import ExpressionBoolShapeExactMixin
from .NodeBases import SideEffectsFromChildrenMixin
from .NodeMakingHelpers import (
    makeConstantReplacementNode,
    wrapExpressionWithNodeSideEffects,
)
from .shapes.BuiltinTypeShapes import tshape_type


class ExpressionBuiltinType1(ExpressionBuiltinSingleArgBase):
    kind = "EXPRESSION_BUILTIN_TYPE1"

    def computeExpression(self, trace_collection):
        value = self.subnode_value

        type_shape = value.getTypeShape()

        if type_shape is not None:
            type_name = type_shape.getTypeName()

            if type_name is not None:
                if isExperimental("assume-type-complete") and hasattr(
                    type_shape, "typical_value"
                ):
                    result = makeConstantReplacementNode(
                        constant=type(type_shape.typical_value),
                        node=self,
                        user_provided=False,
                    )
                elif type_name in __builtins__:
                    result = ExpressionBuiltinRef(
                        builtin_name=type_name, source_ref=value.getSourceReference()
                    )
                else:
                    result = None

                # TODO: Does this even happen to be not None
                if result is not None:
                    result = wrapExpressionWithNodeSideEffects(
                        new_node=result, old_node=value
                    )

                    return (
                        result,
                        "new_builtin",
                        "Replaced predictable type lookup with builtin type '%s'."
                        % (type_name),
                    )

        if value.isCompileTimeConstant():
            value = value.getCompileTimeConstant()

            if type(value) is GenericAlias:
                type_name = "GenericAlias"
            else:
                type_name = value.__class__.__name__

            if type_name in builtin_names:
                new_node = makeExpressionBuiltinRef(
                    builtin_name=type_name,
                    locals_scope=None,
                    source_ref=self.source_ref,
                    module_name=None,
                )
            else:
                new_node = ExpressionBuiltinAnonymousRef(
                    builtin_name=type_name, source_ref=self.source_ref
                )

            return (
                new_node,
                "new_builtin",
                "Replaced predictable type lookup with builtin type '%s'."
                % (type_name),
            )

        return self, None, None

    @staticmethod
    def getTypeShape():
        return tshape_type

    def computeExpressionDrop(self, statement, trace_collection):
        from .NodeMakingHelpers import (
            makeStatementExpressionOnlyReplacementNode,
        )

        result = makeStatementExpressionOnlyReplacementNode(
            expression=self.subnode_value, node=statement
        )

        return (
            result,
            "new_statements",
            """\
Removed type taking for unused result.""",
        )

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return self.subnode_value.mayRaiseException(exception_type)

    def mayHaveSideEffects(self):
        return self.subnode_value.mayHaveSideEffects()


class ExpressionBuiltinSuper1(ChildrenExpressionBuiltinSuper1Mixin, ExpressionBase):
    kind = "EXPRESSION_BUILTIN_SUPER1"

    named_children = ("type_arg",)

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    def __init__(self, type_arg, source_ref):
        ChildrenExpressionBuiltinSuper1Mixin.__init__(
            self,
            type_arg=type_arg,
        )

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        # TODO: Quite some cases should be possible to predict.
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinSuper2(ChildrenExpressionBuiltinSuper2Mixin, ExpressionBase):
    kind = "EXPRESSION_BUILTIN_SUPER2"

    named_children = ("type_arg", "object_arg")

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    def __init__(self, type_arg, object_arg, source_ref):
        ChildrenExpressionBuiltinSuper2Mixin.__init__(
            self,
            type_arg=type_arg,
            object_arg=object_arg,
        )

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        # TODO: Quite some cases should be possible to predict.
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinSuper0(ChildrenExpressionBuiltinSuper0Mixin, ExpressionBase):
    """Python3 argumentless 'super()', using cell and function argument nodes."""

    kind = "EXPRESSION_BUILTIN_SUPER0"

    named_children = ("type_arg", "object_arg")

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    def __init__(self, type_arg, object_arg, source_ref):
        ChildrenExpressionBuiltinSuper0Mixin.__init__(
            self,
            type_arg=type_arg,
            object_arg=object_arg,
        )

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        # TODO: Quite some cases should be possible to predict.
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionCallSuper0(ExpressionCallSuper0Base):
    """Zero-argument call to a shadowed 'super' name."""

    kind = "EXPRESSION_CALL_SUPER0"

    named_children = ("called", "type_arg|optional", "object_arg|optional")
    node_attributes = ("error_message",)

    @staticmethod
    def isExpressionCall():
        return True

    @classmethod
    def fromXML(cls, provider, source_ref, **args):
        # XML serializes node attributes to text, so restore absent values.
        if args.get("error_message") == "None":
            args["error_message"] = None

        return cls(source_ref=source_ref, **args)

    def computeExpression(self, trace_collection):
        self.subnode_called.onContentEscapes(trace_collection)

        if self.subnode_type_arg is not None:
            self.subnode_type_arg.onContentEscapes(trace_collection)
        if self.subnode_object_arg is not None:
            self.subnode_object_arg.onContentEscapes(trace_collection)

        trace_collection.onControlFlowEscape(self)
        trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinIsinstance(
    ChildrenExpressionBuiltinIsinstanceMixin, ExpressionBase
):
    kind = "EXPRESSION_BUILTIN_ISINSTANCE"

    named_children = ("instance", "classes")

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    def __init__(self, instance, classes, source_ref):
        ChildrenExpressionBuiltinIsinstanceMixin.__init__(
            self,
            instance=instance,
            classes=classes,
        )

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        # TODO: Quite some cases should be possible to predict.

        instance = self.subnode_instance

        # TODO: Should be possible to query run time type instead, but we don't
        # have that method yet. Later this will be essential.
        if not instance.isCompileTimeConstant():
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        classes = self.subnode_classes

        if not classes.isCompileTimeConstant():
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        return trace_collection.getCompileTimeComputationResult(
            node=self,
            computation=lambda: isinstance(
                instance.getCompileTimeConstant(), classes.getCompileTimeConstant()
            ),
            description="Built-in call to 'isinstance' computed.",
        )

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionBuiltinIssubclass(
    ChildrenExpressionBuiltinIssubclassMixin, ExpressionBase
):
    kind = "EXPRESSION_BUILTIN_ISSUBCLASS"

    named_children = ("cls", "classes")

    @staticmethod
    def isExpressionBuiltinCall():
        return True

    def __init__(self, cls, classes, source_ref):
        ChildrenExpressionBuiltinIssubclassMixin.__init__(
            self,
            cls=cls,
            classes=classes,
        )

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        # TODO: Quite some cases should be possible to predict.

        cls = self.subnode_cls

        # TODO: Should be possible to query run time type instead, but we don't
        # have that method yet. Later this will be essential.
        if not cls.isCompileTimeConstant():
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        classes = self.subnode_classes

        if not classes.isCompileTimeConstant():
            trace_collection.onExceptionRaiseExit(BaseException)

            return self, None, None

        return trace_collection.getCompileTimeComputationResult(
            node=self,
            computation=lambda: issubclass(
                cls.getCompileTimeConstant(), classes.getCompileTimeConstant()
            ),
            description="Built-in call to 'issubclass' computed.",
        )

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


class ExpressionTypeCheck(
    ExpressionBoolShapeExactMixin,
    SideEffectsFromChildrenMixin,
    ChildrenExpressionTypeCheckMixin,
    ExpressionBase,
):
    kind = "EXPRESSION_TYPE_CHECK"

    named_children = ("cls",)

    def __init__(self, cls, source_ref):
        ChildrenExpressionTypeCheckMixin.__init__(self, cls=cls)

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        # TODO: Quite some cases should be possible to predict, but I am not aware of
        # 100% true Python equivalent at this time.
        return self, None, None

    def mayRaiseException(self, exception_type):
        return self.subnode_cls.mayRaiseException(exception_type)

    @staticmethod
    def mayRaiseExceptionOperation():
        return False


class ExpressionTypeCheckMappingBase(
    ExpressionBoolShapeExactMixin,
    ChildrenExpressionTypeCheckMappingBaseMixin,
    ExpressionBase,
):
    named_children = ("value",)

    def __init__(self, value, source_ref):
        ChildrenExpressionTypeCheckMappingBaseMixin.__init__(self, value=value)
        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        value = self.subnode_value
        has_mapping_subscript_slot = value.getTypeShape().hasShapeSlotMappingSubscript()

        if has_mapping_subscript_slot is None:
            return self, None, None

        return (
            wrapExpressionWithNodeSideEffects(
                new_node=makeConstantReplacementNode(
                    constant=has_mapping_subscript_slot, node=self, user_provided=False
                ),
                old_node=value,
            ),
            "new_constant",
            "Computed mapping protocol check.",
        )

    def mayRaiseException(self, exception_type):
        return self.subnode_value.mayRaiseException(exception_type)

    @staticmethod
    def mayRaiseExceptionOperation():
        return False


class ExpressionTypeCheckMapping(
    SideEffectsFromChildrenMixin, ExpressionTypeCheckMappingBase
):
    kind = "EXPRESSION_TYPE_CHECK_MAPPING"

    python_version_spec = ">= 0x300"


class ExpressionTypeCheckMappingP2(ExpressionTypeCheckMappingBase):
    kind = "EXPRESSION_TYPE_CHECK_MAPPING_P2"

    python_version_spec = "< 0x300"

    def computeExpression(self, trace_collection):
        result = ExpressionTypeCheckMappingBase.computeExpression(
            self, trace_collection
        )

        # Python 2's PyMapping_Check can look up __getitem__ on old-style instances.
        if result[0] is self:
            self.subnode_value.onContentEscapes(trace_collection)
            trace_collection.onControlFlowEscape(self)

        return result


def makeExpressionTypeCheckMapping(value, source_ref):
    if python_version < 0x300:
        return ExpressionTypeCheckMappingP2(value=value, source_ref=source_ref)
    else:
        return ExpressionTypeCheckMapping(value=value, source_ref=source_ref)


class ExpressionSubtypeCheck(
    ExpressionBoolShapeExactMixin,
    SideEffectsFromChildrenMixin,
    ExpressionSubtypeCheckBase,
):
    kind = "EXPRESSION_SUBTYPE_CHECK"

    named_children = ("left", "right")

    auto_compute_handling = "final,no_raise"

    def computeExpression(self, trace_collection):
        # TODO: This needs to check the MRO and can assume the type nature, since it's only coming
        # from re-formulations that guarantee that.
        return self, None, None


class ExpressionTypeAlias(ChildrenExpressionTypeAliasMixin, ExpressionBase):
    kind = "EXPRESSION_TYPE_ALIAS"

    named_children = ("name", "type_params|tuple", "value")

    def __init__(self, name, type_params, value, source_ref):
        ChildrenExpressionTypeAliasMixin.__init__(
            self, name=name, type_params=type_params, value=value
        )

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        # The creation of the type alias itself cannot raise anything that
        # code generation would handle, only the children are evaluated.
        return (
            self.subnode_name.mayRaiseException(exception_type)
            or any(
                type_param.mayRaiseException(exception_type)
                for type_param in self.subnode_type_params
            )
            or self.subnode_value.mayRaiseException(exception_type)
        )


class ExpressionTypeVariableBefore313(
    ExpressionTypeVariableBefore313Base, ExpressionBase
):
    kind = "EXPRESSION_TYPE_VARIABLE_BEFORE313"

    auto_compute_handling = "final,no_raise"
    named_children = (
        "bound|optional",
        "constraints|optional",
    )
    node_attributes = ("name",)

    python_version_spec = ">= 0x3c0, < 0x3d0"


class ExpressionTypeVariableSince313(
    ExpressionTypeVariableSince313Base, ExpressionBase
):
    kind = "EXPRESSION_TYPE_VARIABLE_SINCE313"

    auto_compute_handling = "final,no_raise"
    named_children = (
        "bound|optional",
        "constraints|optional",
        "default_value|optional",
    )
    node_attributes = ("name",)

    python_version_spec = ">= 0x3d0"


def makeExpressionTypeVariable(name, bound, constraints, default_value, source_ref):
    if python_version < 0x3D0:
        assert default_value is None

        return ExpressionTypeVariableBefore313(
            name=name,
            bound=bound,
            constraints=constraints,
            source_ref=source_ref,
        )
    else:
        return ExpressionTypeVariableSince313(
            name=name,
            bound=bound,
            constraints=constraints,
            default_value=default_value,
            source_ref=source_ref,
        )


class _ExpressionTypeParamNameOnlyBase(ExpressionNoSideEffectsMixin, ExpressionBase):
    __slots__ = ("name",)

    def __init__(self, name, source_ref):
        ExpressionBase.__init__(self, source_ref)

        self.name = name

    def finalize(self):
        del self.parent
        del self.name

    def getDetails(self):
        return {"name": self.name}

    @staticmethod
    def getVisitableNodes():
        return ()

    @staticmethod
    def getVisitableNodesNamed():
        return ()

    def computeExpressionRaw(self, trace_collection):
        return self, None, None


class ExpressionTypeVariableTupleBefore313(_ExpressionTypeParamNameOnlyBase):
    kind = "EXPRESSION_TYPE_VARIABLE_TUPLE_BEFORE313"

    python_version_spec = ">= 0x3c0, < 0x3d0"


class ExpressionTypeVariableTupleSince313(
    ExpressionTypeVariableTupleSince313Base, ExpressionBase
):
    kind = "EXPRESSION_TYPE_VARIABLE_TUPLE_SINCE313"

    auto_compute_handling = "final,no_raise"
    named_children = ("default_value|optional",)
    node_attributes = ("name",)

    python_version_spec = ">= 0x3d0"


def makeExpressionTypeVariableTuple(name, default_value, source_ref):
    if python_version < 0x3D0:
        assert default_value is None

        return ExpressionTypeVariableTupleBefore313(
            name=name,
            source_ref=source_ref,
        )
    else:
        return ExpressionTypeVariableTupleSince313(
            name=name,
            default_value=default_value,
            source_ref=source_ref,
        )


class ExpressionParameterSpecificationBefore313(_ExpressionTypeParamNameOnlyBase):
    kind = "EXPRESSION_PARAMETER_SPECIFICATION_BEFORE313"

    python_version_spec = ">= 0x3c0, < 0x3d0"


class ExpressionParameterSpecificationSince313(
    ExpressionParameterSpecificationSince313Base, ExpressionBase
):
    kind = "EXPRESSION_PARAMETER_SPECIFICATION_SINCE313"

    auto_compute_handling = "final,no_raise"
    named_children = ("default_value|optional",)
    node_attributes = ("name",)

    python_version_spec = ">= 0x3d0"


def makeExpressionParameterSpecification(name, default_value, source_ref):
    if python_version < 0x3D0:
        assert default_value is None

        return ExpressionParameterSpecificationBefore313(
            name=name,
            source_ref=source_ref,
        )
    else:
        return ExpressionParameterSpecificationSince313(
            name=name,
            default_value=default_value,
            source_ref=source_ref,
        )


class ExpressionTypeMakeGeneric(ChildrenExpressionTypeMakeGenericMixin, ExpressionBase):
    kind = "EXPRESSION_TYPE_MAKE_GENERIC"

    named_children = ("type_params",)

    def __init__(self, type_params, source_ref):
        ChildrenExpressionTypeMakeGenericMixin.__init__(self, type_params=type_params)

        ExpressionBase.__init__(self, source_ref)

    def computeExpression(self, trace_collection):
        trace_collection.onExceptionRaiseExit(BaseException)

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return True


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
