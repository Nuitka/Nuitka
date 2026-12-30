#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


# We are not avoiding these in generated code at all
# pylint: disable=I0021,line-too-long,too-many-instance-attributes,too-many-lines
# pylint: disable=too-many-arguments,too-many-return-statements,too-many-statements
# pylint: disable=literal-comparison


"""Children having expression bases

WARNING, this code is GENERATED. Modify the template ChildrenHavingMixin.py.j2 instead!

spell-checker: ignore __prepare__ anchor append args autograph buffering capitalize
spell-checker: ignore casefold center chars clear closefd copy count decode default delete
spell-checker: ignore dist distribution_name encode encoding end endswith errors exit_code
spell-checker: ignore expandtabs experimental_attributes experimental_autograph_options
spell-checker: ignore experimental_compile experimental_follow_type_hints
spell-checker: ignore experimental_implements experimental_relax_shapes extend file
spell-checker: ignore fillchar find format format_map formatmap fromkeys func get group
spell-checker: ignore handle has_key haskey index input_signature insert isalnum isalpha
spell-checker: ignore isascii isdecimal isdigit isidentifier islower isnumeric isprintable
spell-checker: ignore isspace istitle isupper item items iterable iteritems iterkeys
spell-checker: ignore itervalues jit_compile join keepends key keys kwargs ljust lower
spell-checker: ignore lstrip maketrans maxsplit mode name new newline object old opener p
spell-checker: ignore package package_or_requirement pairs partition path pop popitem
spell-checker: ignore prefix prepare reduce_retracing remove replace resource
spell-checker: ignore resource_name reverse rfind rindex rjust rpartition rsplit rstrip s
spell-checker: ignore sep setdefault sort split splitlines start startswith stop strip sub
spell-checker: ignore suffix swapcase table tabsize title translate update upper use_errno
spell-checker: ignore use_last_error value values viewitems viewkeys viewvalues width
spell-checker: ignore winmode zfill
"""

# Loop unrolling over child names, pylint: disable=too-many-branches

from abc import abstractmethod

from .Checkers import convertNoneConstantToNone
from .ExpressionBases import ExpressionBase
from .NodeMakingHelpers import wrapExpressionWithSideEffects


class _NoChildHavingFinalNoRaiseMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def finalize(self):
        del self.parent

    def computeExpressionRaw(self, trace_collection):

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    @staticmethod
    def mayRaiseException(exception_type):
        return False

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        pass


ExpressionImportlibMetadataBackportEntryPointValueRefBase = (
    _NoChildHavingFinalNoRaiseMixin
)
ExpressionImportlibMetadataEntryPointValueRefBase = _NoChildHavingFinalNoRaiseMixin


class _NoChildHavingFinalNoRaiseRelativePathMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, relative_path, source_ref):
        self.relative_path = relative_path

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "relative_path": self.relative_path,
        }

    def getVisitableNodes(self):
        return ()

    def getVisitableNodesNamed(self):
        return ()

    def replaceChild(self, old_node, new_node):
        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {}

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

    def computeExpressionRaw(self, trace_collection):

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    @staticmethod
    def mayRaiseException(exception_type):
        return False

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        pass


ExpressionRuntimePathBase = _NoChildHavingFinalNoRaiseRelativePathMixin


class _ChildHavingArgsTupleFinalNoRaiseMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, args, source_ref):
        assert type(args) is tuple

        for val in args:
            val.parent = self

        self.subnode_args = args

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return self.subnode_args

    def getVisitableNodesNamed(self):
        return (("args", self.subnode_args),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_args
        if old_node in value:
            if new_node is not None:
                new_node.parent = self

                self.subnode_args = tuple(
                    (val if val is not old_node else new_node) for val in value
                )
            else:
                self.subnode_args = tuple(val for val in value if val is not old_node)

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "args": tuple(v.makeClone() for v in self.subnode_args),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        for c in self.subnode_args:
            c.finalize()
        del self.subnode_args

    def computeExpressionRaw(self, trace_collection):
        old_subnode_args = self.subnode_args

        for sub_expression in old_subnode_args:
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=self.subnode_args[
                        : old_subnode_args.index(sub_expression)
                    ],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return any(
            value.mayRaiseException(exception_type) for value in self.subnode_args
        )

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        for element in self.subnode_args:
            element.collectVariableAccesses(emit_variable)


ExpressionBuiltinMakeExceptionBase = _ChildHavingArgsTupleFinalNoRaiseMixin


class _ChildHavingArgsTupleOperationMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, args, source_ref):
        assert type(args) is tuple

        for val in args:
            val.parent = self

        self.subnode_args = args

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return self.subnode_args

    def getVisitableNodesNamed(self):
        return (("args", self.subnode_args),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_args
        if old_node in value:
            if new_node is not None:
                new_node.parent = self

                self.subnode_args = tuple(
                    (val if val is not old_node else new_node) for val in value
                )
            else:
                self.subnode_args = tuple(val for val in value if val is not old_node)

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "args": tuple(v.makeClone() for v in self.subnode_args),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        for c in self.subnode_args:
            c.finalize()
        del self.subnode_args

    def computeExpressionRaw(self, trace_collection):
        old_subnode_args = self.subnode_args

        for sub_expression in old_subnode_args:
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=self.subnode_args[
                        : old_subnode_args.index(sub_expression)
                    ],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self.computeExpression(trace_collection)

    def mayRaiseException(self, exception_type):
        return (
            any(value.mayRaiseException(exception_type) for value in self.subnode_args)
            or self.mayRaiseExceptionOperation()
        )

    @abstractmethod
    def mayRaiseExceptionOperation(self):
        pass

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        for element in self.subnode_args:
            element.collectVariableAccesses(emit_variable)


ExpressionBuiltinMakeExceptionMayRaiseBase = _ChildHavingArgsTupleOperationMixin


class _ChildrenHavingArgsTupleNameOptionalFinalNoRaiseForRaiseMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, args, name, for_raise, source_ref):
        assert type(args) is tuple

        for val in args:
            val.parent = self

        self.subnode_args = args

        if name is not None:
            name.parent = self

        self.subnode_name = name

        self.for_raise = for_raise

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "for_raise": self.for_raise,
        }

    def getVisitableNodes(self):
        result = []
        result.extend(self.subnode_args)
        if self.subnode_name is not None:
            result.append(self.subnode_name)
        return result

    def getVisitableNodesNamed(self):
        return (
            ("args", self.subnode_args),
            ("name", self.subnode_name),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_args
        if old_node in value:
            if new_node is not None:
                new_node.parent = self

                self.subnode_args = tuple(
                    (val if val is not old_node else new_node) for val in value
                )
            else:
                self.subnode_args = tuple(val for val in value if val is not old_node)

            return

        value = self.subnode_name
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_name = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "args": tuple(v.makeClone() for v in self.subnode_args),
            "name": (
                self.subnode_name.makeClone() if self.subnode_name is not None else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        for c in self.subnode_args:
            c.finalize()
        del self.subnode_args
        if self.subnode_name is not None:
            self.subnode_name.finalize()
        del self.subnode_name

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return any(
            value.mayRaiseException(exception_type) for value in self.subnode_args
        ) or (
            self.subnode_name is not None
            and self.subnode_name.mayRaiseException(exception_type)
        )

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        for element in self.subnode_args:
            element.collectVariableAccesses(emit_variable)
        subnode_name = self.subnode_name

        if subnode_name is not None:
            self.subnode_name.collectVariableAccesses(emit_variable)


ExpressionBuiltinMakeExceptionNameErrorBase = (
    _ChildrenHavingArgsTupleNameOptionalFinalNoRaiseForRaiseMixin
)


class _ChildrenHavingArgsTupleNameOptionalObjOptionalFinalNoRaiseForRaiseMixin(
    ExpressionBase
):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, args, name, obj, for_raise, source_ref):
        assert type(args) is tuple

        for val in args:
            val.parent = self

        self.subnode_args = args

        if name is not None:
            name.parent = self

        self.subnode_name = name

        if obj is not None:
            obj.parent = self

        self.subnode_obj = obj

        self.for_raise = for_raise

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "for_raise": self.for_raise,
        }

    def getVisitableNodes(self):
        result = []
        result.extend(self.subnode_args)
        if self.subnode_name is not None:
            result.append(self.subnode_name)
        if self.subnode_obj is not None:
            result.append(self.subnode_obj)
        return result

    def getVisitableNodesNamed(self):
        return (
            ("args", self.subnode_args),
            ("name", self.subnode_name),
            ("obj", self.subnode_obj),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_args
        if old_node in value:
            if new_node is not None:
                new_node.parent = self

                self.subnode_args = tuple(
                    (val if val is not old_node else new_node) for val in value
                )
            else:
                self.subnode_args = tuple(val for val in value if val is not old_node)

            return

        value = self.subnode_name
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_name = new_node

            return

        value = self.subnode_obj
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_obj = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "args": tuple(v.makeClone() for v in self.subnode_args),
            "name": (
                self.subnode_name.makeClone() if self.subnode_name is not None else None
            ),
            "obj": (
                self.subnode_obj.makeClone() if self.subnode_obj is not None else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        for c in self.subnode_args:
            c.finalize()
        del self.subnode_args
        if self.subnode_name is not None:
            self.subnode_name.finalize()
        del self.subnode_name
        if self.subnode_obj is not None:
            self.subnode_obj.finalize()
        del self.subnode_obj

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return (
            any(value.mayRaiseException(exception_type) for value in self.subnode_args)
            or (
                self.subnode_name is not None
                and self.subnode_name.mayRaiseException(exception_type)
            )
            or (
                self.subnode_obj is not None
                and self.subnode_obj.mayRaiseException(exception_type)
            )
        )

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        for element in self.subnode_args:
            element.collectVariableAccesses(emit_variable)
        subnode_name = self.subnode_name

        if subnode_name is not None:
            self.subnode_name.collectVariableAccesses(emit_variable)
        subnode_obj = self.subnode_obj

        if subnode_obj is not None:
            self.subnode_obj.collectVariableAccesses(emit_variable)


ExpressionBuiltinMakeExceptionAttributeErrorBase = (
    _ChildrenHavingArgsTupleNameOptionalObjOptionalFinalNoRaiseForRaiseMixin
)


class _ChildrenHavingArgsTupleNameOptionalPathOptionalFinalNoRaiseForRaiseMixin(
    ExpressionBase
):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, args, name, path, for_raise, source_ref):
        assert type(args) is tuple

        for val in args:
            val.parent = self

        self.subnode_args = args

        if name is not None:
            name.parent = self

        self.subnode_name = name

        if path is not None:
            path.parent = self

        self.subnode_path = path

        self.for_raise = for_raise

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "for_raise": self.for_raise,
        }

    def getVisitableNodes(self):
        result = []
        result.extend(self.subnode_args)
        if self.subnode_name is not None:
            result.append(self.subnode_name)
        if self.subnode_path is not None:
            result.append(self.subnode_path)
        return result

    def getVisitableNodesNamed(self):
        return (
            ("args", self.subnode_args),
            ("name", self.subnode_name),
            ("path", self.subnode_path),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_args
        if old_node in value:
            if new_node is not None:
                new_node.parent = self

                self.subnode_args = tuple(
                    (val if val is not old_node else new_node) for val in value
                )
            else:
                self.subnode_args = tuple(val for val in value if val is not old_node)

            return

        value = self.subnode_name
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_name = new_node

            return

        value = self.subnode_path
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_path = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "args": tuple(v.makeClone() for v in self.subnode_args),
            "name": (
                self.subnode_name.makeClone() if self.subnode_name is not None else None
            ),
            "path": (
                self.subnode_path.makeClone() if self.subnode_path is not None else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        for c in self.subnode_args:
            c.finalize()
        del self.subnode_args
        if self.subnode_name is not None:
            self.subnode_name.finalize()
        del self.subnode_name
        if self.subnode_path is not None:
            self.subnode_path.finalize()
        del self.subnode_path

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return (
            any(value.mayRaiseException(exception_type) for value in self.subnode_args)
            or (
                self.subnode_name is not None
                and self.subnode_name.mayRaiseException(exception_type)
            )
            or (
                self.subnode_path is not None
                and self.subnode_path.mayRaiseException(exception_type)
            )
        )

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        for element in self.subnode_args:
            element.collectVariableAccesses(emit_variable)
        subnode_name = self.subnode_name

        if subnode_name is not None:
            self.subnode_name.collectVariableAccesses(emit_variable)
        subnode_path = self.subnode_path

        if subnode_path is not None:
            self.subnode_path.collectVariableAccesses(emit_variable)


ExpressionBuiltinMakeExceptionImportErrorBase = (
    _ChildrenHavingArgsTupleNameOptionalPathOptionalFinalNoRaiseForRaiseMixin
)


class _ChildrenHavingBoundOptionalConstraintsOptionalFinalNoRaiseNameMixin(
    ExpressionBase
):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, bound, constraints, name, source_ref):
        if bound is not None:
            bound.parent = self

        self.subnode_bound = bound

        if constraints is not None:
            constraints.parent = self

        self.subnode_constraints = constraints

        self.name = name

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "name": self.name,
        }

    def getVisitableNodes(self):
        result = []
        if self.subnode_bound is not None:
            result.append(self.subnode_bound)
        if self.subnode_constraints is not None:
            result.append(self.subnode_constraints)
        return result

    def getVisitableNodesNamed(self):
        return (
            ("bound", self.subnode_bound),
            ("constraints", self.subnode_constraints),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_bound
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_bound = new_node

            return

        value = self.subnode_constraints
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_constraints = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "bound": (
                self.subnode_bound.makeClone()
                if self.subnode_bound is not None
                else None
            ),
            "constraints": (
                self.subnode_constraints.makeClone()
                if self.subnode_constraints is not None
                else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        if self.subnode_bound is not None:
            self.subnode_bound.finalize()
        del self.subnode_bound
        if self.subnode_constraints is not None:
            self.subnode_constraints.finalize()
        del self.subnode_constraints

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return (
            self.subnode_bound is not None
            and self.subnode_bound.mayRaiseException(exception_type)
        ) or (
            self.subnode_constraints is not None
            and self.subnode_constraints.mayRaiseException(exception_type)
        )

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        subnode_bound = self.subnode_bound

        if subnode_bound is not None:
            self.subnode_bound.collectVariableAccesses(emit_variable)
        subnode_constraints = self.subnode_constraints

        if subnode_constraints is not None:
            self.subnode_constraints.collectVariableAccesses(emit_variable)


ExpressionTypeVariableBefore313Base = (
    _ChildrenHavingBoundOptionalConstraintsOptionalFinalNoRaiseNameMixin
)


class _ChildrenHavingBoundOptionalConstraintsOptionalDefaultValueOptionalFinalNoRaiseNameMixin(
    ExpressionBase
):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, bound, constraints, default_value, name, source_ref):
        if bound is not None:
            bound.parent = self

        self.subnode_bound = bound

        if constraints is not None:
            constraints.parent = self

        self.subnode_constraints = constraints

        if default_value is not None:
            default_value.parent = self

        self.subnode_default_value = default_value

        self.name = name

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "name": self.name,
        }

    def getVisitableNodes(self):
        result = []
        if self.subnode_bound is not None:
            result.append(self.subnode_bound)
        if self.subnode_constraints is not None:
            result.append(self.subnode_constraints)
        if self.subnode_default_value is not None:
            result.append(self.subnode_default_value)
        return result

    def getVisitableNodesNamed(self):
        return (
            ("bound", self.subnode_bound),
            ("constraints", self.subnode_constraints),
            ("default_value", self.subnode_default_value),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_bound
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_bound = new_node

            return

        value = self.subnode_constraints
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_constraints = new_node

            return

        value = self.subnode_default_value
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_default_value = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "bound": (
                self.subnode_bound.makeClone()
                if self.subnode_bound is not None
                else None
            ),
            "constraints": (
                self.subnode_constraints.makeClone()
                if self.subnode_constraints is not None
                else None
            ),
            "default_value": (
                self.subnode_default_value.makeClone()
                if self.subnode_default_value is not None
                else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        if self.subnode_bound is not None:
            self.subnode_bound.finalize()
        del self.subnode_bound
        if self.subnode_constraints is not None:
            self.subnode_constraints.finalize()
        del self.subnode_constraints
        if self.subnode_default_value is not None:
            self.subnode_default_value.finalize()
        del self.subnode_default_value

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return (
            (
                self.subnode_bound is not None
                and self.subnode_bound.mayRaiseException(exception_type)
            )
            or (
                self.subnode_constraints is not None
                and self.subnode_constraints.mayRaiseException(exception_type)
            )
            or (
                self.subnode_default_value is not None
                and self.subnode_default_value.mayRaiseException(exception_type)
            )
        )

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        subnode_bound = self.subnode_bound

        if subnode_bound is not None:
            self.subnode_bound.collectVariableAccesses(emit_variable)
        subnode_constraints = self.subnode_constraints

        if subnode_constraints is not None:
            self.subnode_constraints.collectVariableAccesses(emit_variable)
        subnode_default_value = self.subnode_default_value

        if subnode_default_value is not None:
            self.subnode_default_value.collectVariableAccesses(emit_variable)


ExpressionTypeVariableSince313Base = _ChildrenHavingBoundOptionalConstraintsOptionalDefaultValueOptionalFinalNoRaiseNameMixin


class _ChildrenHavingCallableArgSentinelFinalMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, callable_arg, sentinel_arg, source_ref):
        callable_arg.parent = self

        self.subnode_callable_arg = callable_arg

        sentinel_arg.parent = self

        self.subnode_sentinel = sentinel_arg

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return (
            self.subnode_callable_arg,
            self.subnode_sentinel,
        )

    def getVisitableNodesNamed(self):
        return (
            ("callable_arg", self.subnode_callable_arg),
            ("sentinel", self.subnode_sentinel),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_callable_arg
        if old_node is value:
            new_node.parent = self

            self.subnode_callable_arg = new_node

            return

        value = self.subnode_sentinel
        if old_node is value:
            new_node.parent = self

            self.subnode_sentinel = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "callable_arg": self.subnode_callable_arg.makeClone(),
            "sentinel_arg": self.subnode_sentinel.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_callable_arg.finalize()
        del self.subnode_callable_arg
        self.subnode_sentinel.finalize()
        del self.subnode_sentinel

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        trace_collection.onExceptionRaiseExit(BaseException)
        return self, None, None

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_callable_arg.collectVariableAccesses(emit_variable)
        self.subnode_sentinel.collectVariableAccesses(emit_variable)


ExpressionBuiltinIter2Base = _ChildrenHavingCallableArgSentinelFinalMixin


class _ChildHavingCalledCodeNameExpectedValueTypeShapeMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, called, type_shape, code_name, expected_value, source_ref):
        called.parent = self

        self.subnode_called = called

        self.type_shape = type_shape
        self.code_name = code_name
        self.expected_value = expected_value

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "type_shape": self.type_shape,
            "code_name": self.code_name,
            "expected_value": self.expected_value,
        }

    def getVisitableNodes(self):
        return (self.subnode_called,)

    def getVisitableNodesNamed(self):
        return (("called", self.subnode_called),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_called
        if old_node is value:
            new_node.parent = self

            self.subnode_called = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "called": self.subnode_called.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_called.finalize()
        del self.subnode_called

    def computeExpressionRaw(self, trace_collection):
        expression = trace_collection.onExpression(self.subnode_called)

        if expression.willRaiseAnyException():
            return (
                expression,
                "new_raise",
                lambda: "For '%s' the child expression '%s' will raise."
                % (self.getChildNameNice(), expression.getChildNameNice()),
            )

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_called.collectVariableAccesses(emit_variable)


ExpressionCallClassPrepareCommonBaseGeneratedBase = (
    _ChildHavingCalledCodeNameExpectedValueTypeShapeMixin
)


class _ChildrenHavingCalledTypeArgOptionalObjectArgOptionalErrorMessageMixin(
    ExpressionBase
):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, called, type_arg, object_arg, error_message, source_ref):
        called.parent = self

        self.subnode_called = called

        if type_arg is not None:
            type_arg.parent = self

        self.subnode_type_arg = type_arg

        if object_arg is not None:
            object_arg.parent = self

        self.subnode_object_arg = object_arg

        self.error_message = error_message

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "error_message": self.error_message,
        }

    def getVisitableNodes(self):
        result = [
            self.subnode_called,
        ]
        if self.subnode_type_arg is not None:
            result.append(self.subnode_type_arg)
        if self.subnode_object_arg is not None:
            result.append(self.subnode_object_arg)
        return result

    def getVisitableNodesNamed(self):
        return (
            ("called", self.subnode_called),
            ("type_arg", self.subnode_type_arg),
            ("object_arg", self.subnode_object_arg),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_called
        if old_node is value:
            new_node.parent = self

            self.subnode_called = new_node

            return

        value = self.subnode_type_arg
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_type_arg = new_node

            return

        value = self.subnode_object_arg
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_object_arg = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "called": self.subnode_called.makeClone(),
            "type_arg": (
                self.subnode_type_arg.makeClone()
                if self.subnode_type_arg is not None
                else None
            ),
            "object_arg": (
                self.subnode_object_arg.makeClone()
                if self.subnode_object_arg is not None
                else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_called.finalize()
        del self.subnode_called
        if self.subnode_type_arg is not None:
            self.subnode_type_arg.finalize()
        del self.subnode_type_arg
        if self.subnode_object_arg is not None:
            self.subnode_object_arg.finalize()
        del self.subnode_object_arg

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_called.collectVariableAccesses(emit_variable)
        subnode_type_arg = self.subnode_type_arg

        if subnode_type_arg is not None:
            self.subnode_type_arg.collectVariableAccesses(emit_variable)
        subnode_object_arg = self.subnode_object_arg

        if subnode_object_arg is not None:
            self.subnode_object_arg.collectVariableAccesses(emit_variable)


ExpressionCallSuper0Base = (
    _ChildrenHavingCalledTypeArgOptionalObjectArgOptionalErrorMessageMixin
)


class _ChildHavingDefaultValueOptionalFinalNoRaiseNameMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, default_value, name, source_ref):
        if default_value is not None:
            default_value.parent = self

        self.subnode_default_value = default_value

        self.name = name

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "name": self.name,
        }

    def getVisitableNodes(self):
        if self.subnode_default_value is None:
            return ()

        return (self.subnode_default_value,)

    def getVisitableNodesNamed(self):
        return (("default_value", self.subnode_default_value),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_default_value
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_default_value = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "default_value": (
                self.subnode_default_value.makeClone()
                if self.subnode_default_value is not None
                else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        if self.subnode_default_value is not None:
            self.subnode_default_value.finalize()
        del self.subnode_default_value

    def computeExpressionRaw(self, trace_collection):
        expression = self.subnode_default_value

        if expression is not None:
            expression = trace_collection.onExpression(expression)

            if expression.willRaiseAnyException():
                return (
                    expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return (
            self.subnode_default_value is not None
            and self.subnode_default_value.mayRaiseException(exception_type)
        )

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        subnode_default_value = self.subnode_default_value

        if subnode_default_value is not None:
            self.subnode_default_value.collectVariableAccesses(emit_variable)


ExpressionParameterSpecificationSince313Base = (
    _ChildHavingDefaultValueOptionalFinalNoRaiseNameMixin
)
ExpressionTypeVariableTupleSince313Base = (
    _ChildHavingDefaultValueOptionalFinalNoRaiseNameMixin
)


class _ChildHavingDistributionNameFinalChildrenMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, distribution_name, source_ref):
        distribution_name.parent = self

        self.subnode_distribution_name = distribution_name

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return (self.subnode_distribution_name,)

    def getVisitableNodesNamed(self):
        return (("distribution_name", self.subnode_distribution_name),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_distribution_name
        if old_node is value:
            new_node.parent = self

            self.subnode_distribution_name = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "distribution_name": self.subnode_distribution_name.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_distribution_name.finalize()
        del self.subnode_distribution_name

    def computeExpressionRaw(self, trace_collection):

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_distribution_name.collectVariableAccesses(emit_variable)


ExpressionImportlibMetadataBackportDistributionFailedCallBase = (
    _ChildHavingDistributionNameFinalChildrenMixin
)
ExpressionImportlibMetadataDistributionFailedCallBase = (
    _ChildHavingDistributionNameFinalChildrenMixin
)


class _ChildHavingElementsTupleFinalNoRaiseMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, elements, source_ref):
        assert type(elements) is tuple

        for val in elements:
            val.parent = self

        self.subnode_elements = elements

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return self.subnode_elements

    def getVisitableNodesNamed(self):
        return (("elements", self.subnode_elements),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_elements
        if old_node in value:
            if new_node is not None:
                new_node.parent = self

                self.subnode_elements = tuple(
                    (val if val is not old_node else new_node) for val in value
                )
            else:
                self.subnode_elements = tuple(
                    val for val in value if val is not old_node
                )

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "elements": tuple(v.makeClone() for v in self.subnode_elements),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        for c in self.subnode_elements:
            c.finalize()
        del self.subnode_elements

    def computeExpressionRaw(self, trace_collection):
        old_subnode_elements = self.subnode_elements

        for sub_expression in old_subnode_elements:
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=self.subnode_elements[
                        : old_subnode_elements.index(sub_expression)
                    ],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return any(
            value.mayRaiseException(exception_type) for value in self.subnode_elements
        )

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        for element in self.subnode_elements:
            element.collectVariableAccesses(emit_variable)


ExpressionImportlibMetadataBackportEntryPointsValueRefBase = (
    _ChildHavingElementsTupleFinalNoRaiseMixin
)
ExpressionImportlibMetadataEntryPointsValueRefBase = (
    _ChildHavingElementsTupleFinalNoRaiseMixin
)


class _ChildHavingExpressionAttributeNameMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, expression, attribute_name, source_ref):
        expression.parent = self

        self.subnode_expression = expression

        self.attribute_name = attribute_name

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "attribute_name": self.attribute_name,
        }

    def getVisitableNodes(self):
        return (self.subnode_expression,)

    def getVisitableNodesNamed(self):
        return (("expression", self.subnode_expression),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_expression
        if old_node is value:
            new_node.parent = self

            self.subnode_expression = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "expression": self.subnode_expression.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_expression.finalize()
        del self.subnode_expression

    def computeExpressionRaw(self, trace_collection):
        expression = trace_collection.onExpression(self.subnode_expression)

        if expression.willRaiseAnyException():
            return (
                expression,
                "new_raise",
                lambda: "For '%s' the child expression '%s' will raise."
                % (self.getChildNameNice(), expression.getChildNameNice()),
            )

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_expression.collectVariableAccesses(emit_variable)


ExpressionAttributeLookupBase = _ChildHavingExpressionAttributeNameMixin


class _ChildrenHavingExpressionNameRaiseWaitConstantNameMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, expression, name, source_ref):
        expression.parent = self

        self.subnode_expression = expression

        name.parent = self

        self.subnode_name = name

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return (
            self.subnode_expression,
            self.subnode_name,
        )

    def getVisitableNodesNamed(self):
        return (
            ("expression", self.subnode_expression),
            ("name", self.subnode_name),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_expression
        if old_node is value:
            new_node.parent = self

            self.subnode_expression = new_node

            return

        value = self.subnode_name
        if old_node is value:
            new_node.parent = self

            self.subnode_name = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "expression": self.subnode_expression.makeClone(),
            "name": self.subnode_name.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_expression.finalize()
        del self.subnode_expression
        self.subnode_name.finalize()
        del self.subnode_name

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        if self.subnode_name.isCompileTimeConstant():
            try:
                return self.computeExpressionConstantName(trace_collection)
            finally:
                trace_collection.onExceptionRaiseExit(BaseException)

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_expression.collectVariableAccesses(emit_variable)
        self.subnode_name.collectVariableAccesses(emit_variable)

    @abstractmethod
    def computeExpressionConstantName(self, trace_collection):
        """Called when attribute 'name' is constant."""


ExpressionBuiltinDelattrBase = _ChildrenHavingExpressionNameRaiseWaitConstantNameMixin
ExpressionBuiltinHasattrBase = _ChildrenHavingExpressionNameRaiseWaitConstantNameMixin


class _ChildrenHavingExpressionNameDefaultOptionalRaiseWaitConstantNameMixin(
    ExpressionBase
):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, expression, name, default, source_ref):
        expression.parent = self

        self.subnode_expression = expression

        name.parent = self

        self.subnode_name = name

        if default is not None:
            default.parent = self

        self.subnode_default = default

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        if self.subnode_default is None:
            return (
                self.subnode_expression,
                self.subnode_name,
            )

        return (
            self.subnode_expression,
            self.subnode_name,
            self.subnode_default,
        )

    def getVisitableNodesNamed(self):
        return (
            ("expression", self.subnode_expression),
            ("name", self.subnode_name),
            ("default", self.subnode_default),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_expression
        if old_node is value:
            new_node.parent = self

            self.subnode_expression = new_node

            return

        value = self.subnode_name
        if old_node is value:
            new_node.parent = self

            self.subnode_name = new_node

            return

        value = self.subnode_default
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_default = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "expression": self.subnode_expression.makeClone(),
            "name": self.subnode_name.makeClone(),
            "default": (
                self.subnode_default.makeClone()
                if self.subnode_default is not None
                else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_expression.finalize()
        del self.subnode_expression
        self.subnode_name.finalize()
        del self.subnode_name
        if self.subnode_default is not None:
            self.subnode_default.finalize()
        del self.subnode_default

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        if self.subnode_name.isCompileTimeConstant():
            try:
                return self.computeExpressionConstantName(trace_collection)
            finally:
                trace_collection.onExceptionRaiseExit(BaseException)

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_expression.collectVariableAccesses(emit_variable)
        self.subnode_name.collectVariableAccesses(emit_variable)
        subnode_default = self.subnode_default

        if subnode_default is not None:
            self.subnode_default.collectVariableAccesses(emit_variable)

    @abstractmethod
    def computeExpressionConstantName(self, trace_collection):
        """Called when attribute 'name' is constant."""


ExpressionBuiltinGetattrBase = (
    _ChildrenHavingExpressionNameDefaultOptionalRaiseWaitConstantNameMixin
)


class _ChildrenHavingExpressionNameValueRaiseWaitConstantNameMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, expression, name, value, source_ref):
        expression.parent = self

        self.subnode_expression = expression

        name.parent = self

        self.subnode_name = name

        value.parent = self

        self.subnode_value = value

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return (
            self.subnode_expression,
            self.subnode_name,
            self.subnode_value,
        )

    def getVisitableNodesNamed(self):
        return (
            ("expression", self.subnode_expression),
            ("name", self.subnode_name),
            ("value", self.subnode_value),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_expression
        if old_node is value:
            new_node.parent = self

            self.subnode_expression = new_node

            return

        value = self.subnode_name
        if old_node is value:
            new_node.parent = self

            self.subnode_name = new_node

            return

        value = self.subnode_value
        if old_node is value:
            new_node.parent = self

            self.subnode_value = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "expression": self.subnode_expression.makeClone(),
            "name": self.subnode_name.makeClone(),
            "value": self.subnode_value.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_expression.finalize()
        del self.subnode_expression
        self.subnode_name.finalize()
        del self.subnode_name
        self.subnode_value.finalize()
        del self.subnode_value

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        if self.subnode_name.isCompileTimeConstant():
            try:
                return self.computeExpressionConstantName(trace_collection)
            finally:
                trace_collection.onExceptionRaiseExit(BaseException)

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_expression.collectVariableAccesses(emit_variable)
        self.subnode_name.collectVariableAccesses(emit_variable)
        self.subnode_value.collectVariableAccesses(emit_variable)

    @abstractmethod
    def computeExpressionConstantName(self, trace_collection):
        """Called when attribute 'name' is constant."""


ExpressionBuiltinSetattrBase = (
    _ChildrenHavingExpressionNameValueRaiseWaitConstantNameMixin
)


class _ChildHavingInterpolationsTupleStrValuesMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, interpolations, str_values, source_ref):
        assert type(interpolations) is tuple

        for val in interpolations:
            val.parent = self

        self.subnode_interpolations = interpolations

        self.str_values = str_values

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "str_values": self.str_values,
        }

    def getVisitableNodes(self):
        return self.subnode_interpolations

    def getVisitableNodesNamed(self):
        return (("interpolations", self.subnode_interpolations),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_interpolations
        if old_node in value:
            if new_node is not None:
                new_node.parent = self

                self.subnode_interpolations = tuple(
                    (val if val is not old_node else new_node) for val in value
                )
            else:
                self.subnode_interpolations = tuple(
                    val for val in value if val is not old_node
                )

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "interpolations": tuple(v.makeClone() for v in self.subnode_interpolations),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        for c in self.subnode_interpolations:
            c.finalize()
        del self.subnode_interpolations

    def computeExpressionRaw(self, trace_collection):
        old_subnode_interpolations = self.subnode_interpolations

        for sub_expression in old_subnode_interpolations:
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=self.subnode_interpolations[
                        : old_subnode_interpolations.index(sub_expression)
                    ],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        for element in self.subnode_interpolations:
            element.collectVariableAccesses(emit_variable)


ExpressionTemplateStringBase = _ChildHavingInterpolationsTupleStrValuesMixin


class _ChildrenHavingLeftRightFinalNoRaiseMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, left, right, source_ref):
        left.parent = self

        self.subnode_left = left

        right.parent = self

        self.subnode_right = right

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return (
            self.subnode_left,
            self.subnode_right,
        )

    def getVisitableNodesNamed(self):
        return (
            ("left", self.subnode_left),
            ("right", self.subnode_right),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_left
        if old_node is value:
            new_node.parent = self

            self.subnode_left = new_node

            return

        value = self.subnode_right
        if old_node is value:
            new_node.parent = self

            self.subnode_right = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "left": self.subnode_left.makeClone(),
            "right": self.subnode_right.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_left.finalize()
        del self.subnode_left
        self.subnode_right.finalize()
        del self.subnode_right

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return self.subnode_left.mayRaiseException(
            exception_type
        ) or self.subnode_right.mayRaiseException(exception_type)

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_left.collectVariableAccesses(emit_variable)
        self.subnode_right.collectVariableAccesses(emit_variable)


ExpressionSubtypeCheckBase = _ChildrenHavingLeftRightFinalNoRaiseMixin


class _ChildHavingListArgNoRaiseMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, list_arg, source_ref):
        list_arg.parent = self

        self.subnode_list_arg = list_arg

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return (self.subnode_list_arg,)

    def getVisitableNodesNamed(self):
        return (("list_arg", self.subnode_list_arg),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_list_arg
        if old_node is value:
            new_node.parent = self

            self.subnode_list_arg = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "list_arg": self.subnode_list_arg.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_list_arg.finalize()
        del self.subnode_list_arg

    def computeExpressionRaw(self, trace_collection):
        expression = trace_collection.onExpression(self.subnode_list_arg)

        if expression.willRaiseAnyException():
            return (
                expression,
                "new_raise",
                lambda: "For '%s' the child expression '%s' will raise."
                % (self.getChildNameNice(), expression.getChildNameNice()),
            )

        return self.computeExpression(trace_collection)

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return self.subnode_list_arg.mayRaiseException(exception_type)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_list_arg.collectVariableAccesses(emit_variable)


ExpressionListOperationClearBase = _ChildHavingListArgNoRaiseMixin
ExpressionListOperationReverseBase = _ChildHavingListArgNoRaiseMixin


class _ChildrenHavingListArgItemNoRaiseMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, list_arg, item, source_ref):
        list_arg.parent = self

        self.subnode_list_arg = list_arg

        item.parent = self

        self.subnode_item = item

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return (
            self.subnode_list_arg,
            self.subnode_item,
        )

    def getVisitableNodesNamed(self):
        return (
            ("list_arg", self.subnode_list_arg),
            ("item", self.subnode_item),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_list_arg
        if old_node is value:
            new_node.parent = self

            self.subnode_list_arg = new_node

            return

        value = self.subnode_item
        if old_node is value:
            new_node.parent = self

            self.subnode_item = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "list_arg": self.subnode_list_arg.makeClone(),
            "item": self.subnode_item.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_list_arg.finalize()
        del self.subnode_list_arg
        self.subnode_item.finalize()
        del self.subnode_item

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self.computeExpression(trace_collection)

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return self.subnode_list_arg.mayRaiseException(
            exception_type
        ) or self.subnode_item.mayRaiseException(exception_type)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_list_arg.collectVariableAccesses(emit_variable)
        self.subnode_item.collectVariableAccesses(emit_variable)


ExpressionListOperationAppendBase = _ChildrenHavingListArgItemNoRaiseMixin


class _ChildrenHavingMappingFallbackVariableNameMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, mapping, fallback, variable_name, source_ref):
        mapping.parent = self

        self.subnode_mapping = mapping

        fallback.parent = self

        self.subnode_fallback = fallback

        self.variable_name = variable_name

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "variable_name": self.variable_name,
        }

    def getVisitableNodes(self):
        return (
            self.subnode_mapping,
            self.subnode_fallback,
        )

    def getVisitableNodesNamed(self):
        return (
            ("mapping", self.subnode_mapping),
            ("fallback", self.subnode_fallback),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_mapping
        if old_node is value:
            new_node.parent = self

            self.subnode_mapping = new_node

            return

        value = self.subnode_fallback
        if old_node is value:
            new_node.parent = self

            self.subnode_fallback = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "mapping": self.subnode_mapping.makeClone(),
            "fallback": self.subnode_fallback.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_mapping.finalize()
        del self.subnode_mapping
        self.subnode_fallback.finalize()
        del self.subnode_fallback

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_mapping.collectVariableAccesses(emit_variable)
        self.subnode_fallback.collectVariableAccesses(emit_variable)


ExpressionClassMappingVariableRefOrFallbackBase = (
    _ChildrenHavingMappingFallbackVariableNameMixin
)


class _ChildrenHavingMetaclassNameBasesDictArgClassDeclDictClassDictCellOptionalClassVariableMixin(
    ExpressionBase
):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(
        self,
        metaclass,
        name,
        bases,
        dict_arg,
        class_decl_dict,
        class_dict_cell,
        class_variable,
        source_ref,
    ):
        metaclass.parent = self

        self.subnode_metaclass = metaclass

        name.parent = self

        self.subnode_name = name

        bases.parent = self

        self.subnode_bases = bases

        dict_arg.parent = self

        self.subnode_dict_arg = dict_arg

        class_decl_dict.parent = self

        self.subnode_class_decl_dict = class_decl_dict

        if class_dict_cell is not None:
            class_dict_cell.parent = self

        self.subnode_class_dict_cell = class_dict_cell

        self.class_variable = class_variable

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "class_variable": self.class_variable,
        }

    def getVisitableNodes(self):
        if self.subnode_class_dict_cell is None:
            return (
                self.subnode_metaclass,
                self.subnode_name,
                self.subnode_bases,
                self.subnode_dict_arg,
                self.subnode_class_decl_dict,
            )

        return (
            self.subnode_metaclass,
            self.subnode_name,
            self.subnode_bases,
            self.subnode_dict_arg,
            self.subnode_class_decl_dict,
            self.subnode_class_dict_cell,
        )

    def getVisitableNodesNamed(self):
        return (
            ("metaclass", self.subnode_metaclass),
            ("name", self.subnode_name),
            ("bases", self.subnode_bases),
            ("dict_arg", self.subnode_dict_arg),
            ("class_decl_dict", self.subnode_class_decl_dict),
            ("class_dict_cell", self.subnode_class_dict_cell),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_metaclass
        if old_node is value:
            new_node.parent = self

            self.subnode_metaclass = new_node

            return

        value = self.subnode_name
        if old_node is value:
            new_node.parent = self

            self.subnode_name = new_node

            return

        value = self.subnode_bases
        if old_node is value:
            new_node.parent = self

            self.subnode_bases = new_node

            return

        value = self.subnode_dict_arg
        if old_node is value:
            new_node.parent = self

            self.subnode_dict_arg = new_node

            return

        value = self.subnode_class_decl_dict
        if old_node is value:
            new_node.parent = self

            self.subnode_class_decl_dict = new_node

            return

        value = self.subnode_class_dict_cell
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_class_dict_cell = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "metaclass": self.subnode_metaclass.makeClone(),
            "name": self.subnode_name.makeClone(),
            "bases": self.subnode_bases.makeClone(),
            "dict_arg": self.subnode_dict_arg.makeClone(),
            "class_decl_dict": self.subnode_class_decl_dict.makeClone(),
            "class_dict_cell": (
                self.subnode_class_dict_cell.makeClone()
                if self.subnode_class_dict_cell is not None
                else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_metaclass.finalize()
        del self.subnode_metaclass
        self.subnode_name.finalize()
        del self.subnode_name
        self.subnode_bases.finalize()
        del self.subnode_bases
        self.subnode_dict_arg.finalize()
        del self.subnode_dict_arg
        self.subnode_class_decl_dict.finalize()
        del self.subnode_class_decl_dict
        if self.subnode_class_dict_cell is not None:
            self.subnode_class_dict_cell.finalize()
        del self.subnode_class_dict_cell

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_metaclass.collectVariableAccesses(emit_variable)
        self.subnode_name.collectVariableAccesses(emit_variable)
        self.subnode_bases.collectVariableAccesses(emit_variable)
        self.subnode_dict_arg.collectVariableAccesses(emit_variable)
        self.subnode_class_decl_dict.collectVariableAccesses(emit_variable)
        subnode_class_dict_cell = self.subnode_class_dict_cell

        if subnode_class_dict_cell is not None:
            self.subnode_class_dict_cell.collectVariableAccesses(emit_variable)


ExpressionCallMetaclassBase = _ChildrenHavingMetaclassNameBasesDictArgClassDeclDictClassDictCellOptionalClassVariableMixin


class _ChildrenHavingNameReprValueAutoNoneOperationMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, name, repr_value, source_ref):
        name.parent = self

        self.subnode_name = name

        repr_value = convertNoneConstantToNone(repr_value)
        if repr_value is not None:
            repr_value.parent = self

        self.subnode_repr_value = repr_value

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        if self.subnode_repr_value is None:
            return (self.subnode_name,)

        return (
            self.subnode_name,
            self.subnode_repr_value,
        )

    def getVisitableNodesNamed(self):
        return (
            ("name", self.subnode_name),
            ("repr_value", self.subnode_repr_value),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_name
        if old_node is value:
            new_node.parent = self

            self.subnode_name = new_node

            return

        value = self.subnode_repr_value
        if old_node is value:
            new_node = convertNoneConstantToNone(new_node)
            if new_node is not None:
                new_node.parent = self

            self.subnode_repr_value = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "name": self.subnode_name.makeClone(),
            "repr_value": (
                self.subnode_repr_value.makeClone()
                if self.subnode_repr_value is not None
                else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_name.finalize()
        del self.subnode_name
        if self.subnode_repr_value is not None:
            self.subnode_repr_value.finalize()
        del self.subnode_repr_value

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self.computeExpression(trace_collection)

    def mayRaiseException(self, exception_type):
        return (
            self.subnode_name.mayRaiseException(exception_type)
            or (
                self.subnode_repr_value is not None
                and self.subnode_repr_value.mayRaiseException(exception_type)
            )
            or self.mayRaiseExceptionOperation()
        )

    @abstractmethod
    def mayRaiseExceptionOperation(self):
        pass

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_name.collectVariableAccesses(emit_variable)
        subnode_repr_value = self.subnode_repr_value

        if subnode_repr_value is not None:
            self.subnode_repr_value.collectVariableAccesses(emit_variable)


ExpressionBuiltinSentinelCallBase = _ChildrenHavingNameReprValueAutoNoneOperationMixin


class _ChildHavingPairsTupleFinalNoRaiseMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, pairs, source_ref):
        assert type(pairs) is tuple

        for val in pairs:
            val.parent = self

        self.subnode_pairs = pairs

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return self.subnode_pairs

    def getVisitableNodesNamed(self):
        return (("pairs", self.subnode_pairs),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_pairs
        if old_node in value:
            if new_node is not None:
                new_node.parent = self

                self.subnode_pairs = tuple(
                    (val if val is not old_node else new_node) for val in value
                )
            else:
                self.subnode_pairs = tuple(val for val in value if val is not old_node)

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "pairs": tuple(v.makeClone() for v in self.subnode_pairs),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        for c in self.subnode_pairs:
            c.finalize()
        del self.subnode_pairs

    def computeExpressionRaw(self, trace_collection):
        old_subnode_pairs = self.subnode_pairs

        for sub_expression in old_subnode_pairs:
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=self.subnode_pairs[
                        : old_subnode_pairs.index(sub_expression)
                    ],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return any(
            value.mayRaiseException(exception_type) for value in self.subnode_pairs
        )

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        for element in self.subnode_pairs:
            element.collectVariableAccesses(emit_variable)


ExpressionImportlibMetadataBackportSelectableGroupsValueRefBase = (
    _ChildHavingPairsTupleFinalNoRaiseMixin
)
ExpressionImportlibMetadataSelectableGroupsValueRefBase = (
    _ChildHavingPairsTupleFinalNoRaiseMixin
)


class _ChildHavingPromptOptionalFinalMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, prompt, source_ref):
        if prompt is not None:
            prompt.parent = self

        self.subnode_prompt = prompt

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        if self.subnode_prompt is None:
            return ()

        return (self.subnode_prompt,)

    def getVisitableNodesNamed(self):
        return (("prompt", self.subnode_prompt),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_prompt
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_prompt = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "prompt": (
                self.subnode_prompt.makeClone()
                if self.subnode_prompt is not None
                else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        if self.subnode_prompt is not None:
            self.subnode_prompt.finalize()
        del self.subnode_prompt

    def computeExpressionRaw(self, trace_collection):
        expression = self.subnode_prompt

        if expression is not None:
            expression = trace_collection.onExpression(expression)

            if expression.willRaiseAnyException():
                return (
                    expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        trace_collection.onExceptionRaiseExit(BaseException)
        return self, None, None

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        subnode_prompt = self.subnode_prompt

        if subnode_prompt is not None:
            self.subnode_prompt.collectVariableAccesses(emit_variable)


ExpressionBuiltinInputBase = _ChildHavingPromptOptionalFinalMixin


class _ChildHavingValueFinalNoRaiseMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, value, source_ref):
        value.parent = self

        self.subnode_value = value

        ExpressionBase.__init__(self, source_ref)

    def getVisitableNodes(self):
        return (self.subnode_value,)

    def getVisitableNodesNamed(self):
        return (("value", self.subnode_value),)

    def replaceChild(self, old_node, new_node):
        value = self.subnode_value
        if old_node is value:
            new_node.parent = self

            self.subnode_value = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "value": self.subnode_value.makeClone(),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_value.finalize()
        del self.subnode_value

    def computeExpressionRaw(self, trace_collection):
        expression = trace_collection.onExpression(self.subnode_value)

        if expression.willRaiseAnyException():
            return (
                expression,
                "new_raise",
                lambda: "For '%s' the child expression '%s' will raise."
                % (self.getChildNameNice(), expression.getChildNameNice()),
            )

        return self, None, None

    @staticmethod
    def mayRaiseExceptionOperation():
        return False

    def mayRaiseException(self, exception_type):
        return self.subnode_value.mayRaiseException(exception_type)

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_value.collectVariableAccesses(emit_variable)


ExpressionBuiltinClassmethodBase = _ChildHavingValueFinalNoRaiseMixin
ExpressionBuiltinStaticmethodBase = _ChildHavingValueFinalNoRaiseMixin


class _ChildrenHavingValueFormatSpecOptionalConversionStrValueMixin(ExpressionBase):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __init__(self, value, format_spec, str_value, conversion, source_ref):
        value.parent = self

        self.subnode_value = value

        if format_spec is not None:
            format_spec.parent = self

        self.subnode_format_spec = format_spec

        self.str_value = str_value
        self.conversion = conversion

        ExpressionBase.__init__(self, source_ref)

    def getDetails(self):
        return {
            "str_value": self.str_value,
            "conversion": self.conversion,
        }

    def getVisitableNodes(self):
        if self.subnode_format_spec is None:
            return (self.subnode_value,)

        return (
            self.subnode_value,
            self.subnode_format_spec,
        )

    def getVisitableNodesNamed(self):
        return (
            ("value", self.subnode_value),
            ("format_spec", self.subnode_format_spec),
        )

    def replaceChild(self, old_node, new_node):
        value = self.subnode_value
        if old_node is value:
            new_node.parent = self

            self.subnode_value = new_node

            return

        value = self.subnode_format_spec
        if old_node is value:
            if new_node is not None:
                new_node.parent = self

            self.subnode_format_spec = new_node

            return

        raise AssertionError("Didn't find child", old_node, "in", self)

    def getCloneArgs(self):
        values = {
            "value": self.subnode_value.makeClone(),
            "format_spec": (
                self.subnode_format_spec.makeClone()
                if self.subnode_format_spec is not None
                else None
            ),
        }

        values.update(self.getDetails())

        return values

    def finalize(self):
        del self.parent

        self.subnode_value.finalize()
        del self.subnode_value
        if self.subnode_format_spec is not None:
            self.subnode_format_spec.finalize()
        del self.subnode_format_spec

    def computeExpressionRaw(self, trace_collection):
        for count, sub_expression in enumerate(self.getVisitableNodes()):
            expression = trace_collection.onExpression(sub_expression)

            if expression.willRaiseAnyException():
                sub_expressions = self.getVisitableNodes()

                wrapped_expression = wrapExpressionWithSideEffects(
                    side_effects=sub_expressions[:count],
                    old_node=sub_expression,
                    new_node=expression,
                )

                return (
                    wrapped_expression,
                    "new_raise",
                    lambda: "For '%s' the child expression '%s' will raise."
                    % (self.getChildNameNice(), expression.getChildNameNice()),
                )

        return self.computeExpression(trace_collection)

    @abstractmethod
    def computeExpression(self, trace_collection):
        pass

    def undoVariableTracingRaw(self, trace_collection):
        for child in reversed(self.getVisitableNodes()):
            child.undoVariableTracingRaw(trace_collection)

        self.undoVariableTracing()

    @staticmethod
    def undoVariableTracing():
        pass

    def collectVariableAccesses(self, emit_variable):
        self.subnode_value.collectVariableAccesses(emit_variable)
        subnode_format_spec = self.subnode_format_spec

        if subnode_format_spec is not None:
            self.subnode_format_spec.collectVariableAccesses(emit_variable)


ExpressionTemplateInterpolationBase = (
    _ChildrenHavingValueFormatSpecOptionalConversionStrValueMixin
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
