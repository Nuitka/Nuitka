#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Value trace objects.

Value traces indicate the flow of values and merges their versions for
the SSA (Single State Assignment) form being used in Nuitka.

Values can be seen as:

* Unknown (maybe initialized, maybe not, we cannot know)
* Uninitialized (definitely not initialized, first version)
* Init (definitely initialized, e.g. parameter variables)
* Assign (assignment was done)
* Deleted (del was done, now unassigned, uninitialized)
* Merge (result of diverged code paths, loop potentially)
* Loop (aggregation of value shapes across loop iterations)
"""

from abc import abstractmethod

from nuitka.Constants import compareConstants
from nuitka.nodes.shapes.BuiltinTypeShapes import (
    tshape_bool,
    tshape_bytes,
    tshape_dict,
    tshape_list,
    tshape_str,
    tshape_tuple,
    tshape_type,
    tshape_unicode,
)
from nuitka.nodes.shapes.ControlFlowDescriptions import (
    ControlFlowDescriptionElementBasedEscape,
    ControlFlowDescriptionFullEscape,
    ControlFlowDescriptionNoEscape,
)
from nuitka.nodes.shapes.StandardShapes import (
    ShapeLoopCompleteAlternative,
    ShapeLoopInitialAlternative,
    tshape_uninitialized,
    tshape_unknown,
)
from nuitka.Tracing import my_print
from nuitka.utils.InstanceCounters import (
    counted_del,
    counted_init,
    isCountingInstances,
)


class ValueTraceBase(object):
    # We are going to have many instance attributes, but should strive to minimize, as
    # there is going to be a lot of fluctuation in these objects.

    # Usage counts are small integers, so identity comparisons are intentional.
    # pylint: disable=literal-comparison

    __slots__ = (
        "owner",
        "usage_count",
        "name_usage_count",
        "merge_usage_count",
    )

    if isCountingInstances():
        __del__ = counted_del()

    def __repr__(self):
        return "<%s of %s>" % (self.__class__.__name__, self.owner.getCodeName())

    def dump(self, indent="  "):
        my_print("%s%s %s:" % (indent, self.__class__.__name__, id(self)))

        previous = self.getPrevious()

        if type(previous) is tuple:
            for trace in previous:
                trace.dump(indent + "  ")
        elif previous is not None:
            previous.dump(indent + "  ")

    def getOwner(self):
        return self.owner

    def emitShapeAlternativesForLoop(self, emit, loop_node):
        # Virtual method, pylint: disable=unused-argument
        self.getTypeShape().emitAlternatives(emit)

    @staticmethod
    def isLoopTrace():
        return False

    @staticmethod
    def isLoopDependent():
        """Is the value decision dependent on a loop trace."""
        return False

    def addUsage(self):
        self.usage_count += 1

    def removeUsage(self):
        self.usage_count -= 1

    def addNameUsage(self):
        self.usage_count += 1
        self.name_usage_count += 1

    def removeNameUsage(self):
        self.usage_count -= 1
        self.name_usage_count -= 1

    def addMergeUsage(self):
        self.usage_count += 1
        self.merge_usage_count += 1

    def removeMergeUsage(self):
        self.usage_count -= 1
        self.merge_usage_count -= 1

    def getUsageCount(self):
        return self.usage_count

    def getNameUsageCount(self):
        return self.name_usage_count

    def getMergeUsageCount(self):
        return self.merge_usage_count

    def hasNoMergeOrNameUsage(self):
        return (self.merge_usage_count | self.name_usage_count) is 0

    @staticmethod
    def getPrevious():
        return None

    def isUnchangedResumeTrace(self, loop_entry_trace, context):
        """Is this loop resume trace the loop entry value itself.

        Escape and unknown traces only mean knowledge was lost, not that
        the value identity changed, so they are looked through. Rebinding
        would be an assignment or deletion trace.
        """
        # Virtual method, pylint: disable=unused-argument
        return self is loop_entry_trace

    @abstractmethod
    def isUsingTrace(self):
        """Is the trace indicating a usage of the variable."""

    @abstractmethod
    def isWritingTrace(self):
        """Is the trace writing to the variable."""

    @staticmethod
    def isAssignTrace():
        return False

    @staticmethod
    def isUnassignedTrace():
        return False

    @staticmethod
    def isDeletedTrace():
        return False

    @staticmethod
    def isUninitializedTrace():
        return False

    @staticmethod
    def isInitTrace():
        return False

    @staticmethod
    def isUnknownTrace():
        return False

    @staticmethod
    def isUnknownStartTrace():
        return False

    @staticmethod
    def isStartTrace():
        return False

    @staticmethod
    def isAssignTraceVeryTrusted():
        return False

    @staticmethod
    def isUnknownOrVeryTrustedTrace():
        return False

    @staticmethod
    def isEscapeTrace():
        return False

    @staticmethod
    def isTraceThatNeedsEscape():
        return True

    @staticmethod
    def isMergeTrace():
        return False

    @staticmethod
    def isPlainMergeTrace():
        return False

    @abstractmethod
    def mustHaveValue(self, context=None):
        """Will this definitely have a value."""

    @abstractmethod
    def mustNotHaveValue(self):
        """Will this definitely have no value."""

    def getReplacementNode(self, usage):
        # Virtual method, pylint: disable=no-self-use,unused-argument

        return None

    @staticmethod
    def onReleaseUsage(release_node):
        pass

    @staticmethod
    def onDelUsage(del_node):
        pass

    @staticmethod
    def hasShapeListExact():
        return False

    @staticmethod
    def hasShapeDictionaryExact():
        return False

    @staticmethod
    def hasShapeStrExact():
        return False

    @staticmethod
    def hasShapeUnicodeExact():
        return False

    @staticmethod
    def hasShapeStrOrUnicodeExact():
        return False

    @staticmethod
    def hasShapeBytesExact():
        return False

    @staticmethod
    def hasShapeTypeExact():
        return False

    @staticmethod
    def hasShapeTupleExact():
        return False

    @staticmethod
    def hasShapeBoolExact():
        return False

    @staticmethod
    def getTruthValue():
        return None

    @staticmethod
    def getComparisonValue():
        return False, None

    @staticmethod
    def getExpectedValue():
        return False, None

    @staticmethod
    def getAttributeNode():
        """Node to use for attribute lookups."""
        return None

    @staticmethod
    def getAttributeNodeTrusted():
        """Node to use for attribute lookups, with increased trust.

        Used with hard imports mainly.
        """
        return None

    @staticmethod
    def getAttributeNodeVeryTrusted():
        """Node to use for attribute lookups, with highest trust.

        Used for hard imports mainly.
        """
        return None

    @staticmethod
    def getAttributeNodeVeryTrustedMatching(visited):
        # Virtual method, pylint: disable=unused-argument
        return None

    @staticmethod
    def getIterationSourceNode():
        """Node to use for iteration decisions."""
        return None

    @staticmethod
    def getDictInValue(key):
        """Value to use for dict in decisions."""

        # virtual method, pylint: disable=unused-argument
        return None

    @staticmethod
    def inhibitsClassScopeForwardPropagation():
        return True


class ValueTraceSinglePreviousMixin(object):
    """Mixin for traces that always have exactly one previous trace."""

    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def getPrevious(self):
        return self.previous

    def addNameUsage(self):
        self.usage_count += 1
        self.name_usage_count += 1

        if self.name_usage_count <= 2:
            self.previous.addNameUsage()

    def removeNameUsage(self):
        self.usage_count -= 1
        self.name_usage_count -= 1

        if self.name_usage_count < 2:
            self.previous.removeNameUsage()


class ValueTraceUnassignedBase(ValueTraceBase):
    # Base classes can be abstract, pylint: disable=I0021,abstract-method

    __slots__ = ()

    @staticmethod
    def isUnassignedTrace():
        return True

    @staticmethod
    def getTypeShape():
        return tshape_uninitialized

    @staticmethod
    def getReleaseEscape():
        return ControlFlowDescriptionNoEscape

    def compareValueTrace(self, other):
        # We are unassigned, just need to know if the other one is, pylint: disable=no-self-use
        return other.isUnassignedTrace()

    def mustHaveValue(self, context=None):
        return False

    @staticmethod
    def mustNotHaveValue():
        return True


class ValueTraceStartMixin(object):
    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    @staticmethod
    def isStartTrace():
        return True

    def addUsage(self):
        self.usage_count += 1

    def removeUsage(self):
        self.usage_count -= 1

    def addMergeUsage(self):
        self.usage_count += 1
        self.merge_usage_count += 1

    def removeMergeUsage(self):
        self.usage_count -= 1
        self.merge_usage_count -= 1

    def addNameUsage(self):
        self.usage_count += 1
        self.name_usage_count += 1

    def removeNameUsage(self):
        self.usage_count -= 1
        self.name_usage_count -= 1

    @staticmethod
    def getAttributeNode():
        return None

    @staticmethod
    def getAttributeNodeTrusted():
        return None

    @staticmethod
    def getAttributeNodeVeryTrusted():
        return None


class ValueTraceStartUninitialized(ValueTraceStartMixin, ValueTraceUnassignedBase):
    __slots__ = ()

    @counted_init
    def __init__(self, owner):
        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

    @staticmethod
    def isUninitializedTrace():
        return True

    def isUsingTrace(self):
        return self.usage_count

    @staticmethod
    def isWritingTrace():
        return False

    @staticmethod
    def isTraceThatNeedsEscape():
        return False

    @staticmethod
    def inhibitsClassScopeForwardPropagation():
        return False


class ValueTraceDeleted(ValueTraceSinglePreviousMixin, ValueTraceUnassignedBase):
    """Trace caused by a deletion."""

    __slots__ = (
        "previous",
        "del_node",
    )

    @counted_init
    def __init__(self, owner, previous, del_node):
        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

        self.previous = previous
        self.del_node = del_node

    @staticmethod
    def isDeletedTrace():
        return True

    @staticmethod
    def isUsingTrace():
        return True

    @staticmethod
    def isWritingTrace():
        return True

    def getDelNode(self):
        return self.del_node


class ValueTraceStartInit(ValueTraceStartMixin, ValueTraceBase):
    __slots__ = ()

    @counted_init
    def __init__(self, owner):
        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

    @staticmethod
    def getTypeShape():
        return tshape_unknown

    @staticmethod
    def getReleaseEscape():
        return ControlFlowDescriptionFullEscape

    def compareValueTrace(self, other):
        # We are initialized, just need to know if the other one is, pylint: disable=no-self-use
        return other.isInitTrace()

    @staticmethod
    def isInitTrace():
        return True

    @staticmethod
    def isUsingTrace():
        return True

    @staticmethod
    def isWritingTrace():
        return False

    def mustHaveValue(self, context=None):
        return True

    @staticmethod
    def mustNotHaveValue():
        return False


class ValueTraceStartInitStarArgs(ValueTraceStartInit):
    @staticmethod
    def getTypeShape():
        return tshape_tuple

    @staticmethod
    def getReleaseEscape():
        return ControlFlowDescriptionElementBasedEscape

    @staticmethod
    def hasShapeTupleExact():
        return True


class ValueTraceStartInitStarDict(ValueTraceStartInit):
    @staticmethod
    def getTypeShape():
        return tshape_dict

    @staticmethod
    def getReleaseEscape():
        return ControlFlowDescriptionElementBasedEscape

    @staticmethod
    def hasShapeDictionaryExact():
        return True


class ValueTraceUnknownBase(ValueTraceBase):

    @staticmethod
    def getTypeShape():
        return tshape_unknown

    @staticmethod
    def getReleaseEscape():
        return ControlFlowDescriptionFullEscape

    def compareValueTrace(self, other):
        # We are unknown, just need to know if the other one is, pylint: disable=no-self-use
        return other.isUnknownTrace()

    @staticmethod
    def isUnknownTrace():
        return True

    def isUsingTrace(self):
        return self.usage_count

    @staticmethod
    def isWritingTrace():
        return True

    @staticmethod
    def isUnknownOrVeryTrustedTrace():
        return True

    @staticmethod
    def isTraceThatNeedsEscape():
        return False

    def mustHaveValue(self, context=None):
        return False

    @staticmethod
    def mustNotHaveValue():
        return False


class ValueTraceUnknown(ValueTraceSinglePreviousMixin, ValueTraceUnknownBase):
    __slots__ = ("previous",)

    @counted_init
    def __init__(self, owner, previous):
        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

        self.previous = previous

    def addUsage(self):
        self.usage_count += 1
        self.previous.addUsage()

    def removeUsage(self):
        self.usage_count -= 1
        self.previous.removeUsage()

    def addMergeUsage(self):
        self.usage_count += 1
        self.merge_usage_count += 1
        self.previous.addMergeUsage()

    def removeMergeUsage(self):
        self.usage_count -= 1
        self.merge_usage_count -= 1
        self.previous.removeMergeUsage()

    def getAttributeNode(self):
        # TODO: Differentiate unknown with not previous node from ones with for performance and
        # clarity.
        return self.previous.getAttributeNodeVeryTrusted()

    def getAttributeNodeTrusted(self):
        return self.previous.getAttributeNodeVeryTrusted()

    def getAttributeNodeVeryTrusted(self):
        return self.previous.getAttributeNodeVeryTrusted()

    def getReplacementNode(self, usage):
        very_trusted_node = self.previous.getAttributeNodeVeryTrusted()
        if very_trusted_node is not None and (
            not usage.isExpressionTempVariableRef()
            or not very_trusted_node.isExpressionImportModule()
        ):
            return very_trusted_node.makeClone()

        return None

    def getAttributeNodeVeryTrustedMatching(self, visited):
        if self in visited:
            return Ellipsis

        visited.add(self)

        try:
            return self.previous.getAttributeNodeVeryTrustedMatching(visited)
        finally:
            visited.remove(self)

    def isUnchangedResumeTrace(self, loop_entry_trace, context):
        return self.previous.isUnchangedResumeTrace(loop_entry_trace, context)


class ValueTraceStartUnknown(ValueTraceStartMixin, ValueTraceUnknownBase):

    @counted_init
    def __init__(self, owner):
        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

    __slots__ = ()

    @staticmethod
    def isUnknownStartTrace():
        return True


class ValueTraceEscaped(ValueTraceUnknown):
    __slots__ = ()

    def addUsage(self):
        self.usage_count += 1

        # The previous must be prevented from optimization if still used afterwards.
        if self.usage_count <= 2:
            self.previous.addNameUsage()

    def removeUsage(self):
        self.usage_count -= 1

        # The previous must be prevented from optimization if still used afterwards.
        if self.usage_count < 2:
            self.previous.removeNameUsage()

    def addMergeUsage(self):
        self.usage_count += 1
        if self.usage_count <= 2:
            self.previous.addNameUsage()

        self.merge_usage_count += 1
        if self.merge_usage_count <= 2:
            self.previous.addMergeUsage()

    def removeMergeUsage(self):
        self.usage_count -= 1
        if self.usage_count < 2:
            self.previous.removeNameUsage()

        self.merge_usage_count -= 1
        if self.merge_usage_count < 2:
            self.previous.removeMergeUsage()

    def getTypeShape(self):
        return self.previous.getTypeShape()

    def emitShapeAlternativesForLoop(self, emit, loop_node):
        self.previous.emitShapeAlternativesForLoop(emit, loop_node)

    def mustHaveValue(self, context=None):
        return self.previous.mustHaveValue(context)

    def isLoopDependent(self):
        return self.previous.isLoopDependent()

    def mustNotHaveValue(self):
        return self.previous.mustNotHaveValue()

    def getReplacementNode(self, usage):
        return self.previous.getReplacementNode(usage)

    @staticmethod
    def isUnknownTrace():
        return False

    @staticmethod
    def isUnknownOrVeryTrustedTrace():
        return False

    @staticmethod
    def isEscapeTrace():
        return True

    @staticmethod
    def isWritingTrace():
        return False

    def isUsingTrace(self):
        return self.usage_count

    @staticmethod
    def isTraceThatNeedsEscape():
        return False

    def getAttributeNode(self):
        return self.previous.getAttributeNodeTrusted()

    def getAttributeNodeTrusted(self):
        return self.previous.getAttributeNodeTrusted()

    def getAttributeNodeVeryTrusted(self):
        return self.previous.getAttributeNodeVeryTrusted()

    # For escaped values, these do not have to forget their shape, the mutable ones
    # and the only ones affected.
    def hasShapeListExact(self):
        trusted_node = self.previous.getAttributeNodeTrusted()
        return trusted_node is not None and trusted_node.hasShapeListExact()

    def hasShapeDictionaryExact(self):
        trusted_node = self.previous.getAttributeNodeTrusted()
        return trusted_node is not None and trusted_node.hasShapeDictionaryExact()


class ValueTraceEscapedDefined(ValueTraceUnknown):
    """Escaped module variable value that is still known to be assigned.

    The value may have been rebound or mutated, so its type shape and attribute
    knowledge are unknown, but the variable itself remains bound unless module
    globals are deleted.
    """

    __slots__ = ()

    def mustHaveValue(self, context=None):
        return self.previous.mustHaveValue(context)

    def isUnchangedResumeTrace(self, loop_entry_trace, context):
        return False

    def getAttributeNode(self):
        return None

    def getAttributeNodeTrusted(self):
        return None

    def getAttributeNodeVeryTrusted(self):
        return None

    def getReplacementNode(self, usage):
        return None

    def getAttributeNodeVeryTrustedMatching(self, visited):
        return None

    @staticmethod
    def isUnknownTrace():
        return False

    @staticmethod
    def isUnknownOrVeryTrustedTrace():
        return False

    @staticmethod
    def isEscapeTrace():
        return True

    @staticmethod
    def isWritingTrace():
        return False


class ValueTraceAssignBase(ValueTraceBase):
    __slots__ = ("assign_node",)

    @counted_init
    def __init__(self, owner, assign_node):
        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

        self.assign_node = assign_node

    @staticmethod
    def isAssignTrace():
        return True

    def __repr__(self):
        return "<%s at %s of %s>" % (
            self.__class__.__name__,
            self.assign_node.getSourceReference().getAsString(),
            self.assign_node.subnode_source,
        )

    @staticmethod
    def isUsingTrace():
        return True

    @staticmethod
    def isWritingTrace():
        return True

    def compareValueTrace(self, other):
        return other.isAssignTrace() and self.assign_node is other.assign_node

    def mustHaveValue(self, context=None):
        return True

    @staticmethod
    def mustNotHaveValue():
        return False

    def getTypeShape(self):
        return self.assign_node.getTypeShape()

    def getReleaseEscape(self):
        return self.assign_node.getReleaseEscape()

    def getAssignNode(self):
        return self.assign_node

    def hasShapeListExact(self):
        return self.assign_node.subnode_source.hasShapeListExact()

    def hasShapeDictionaryExact(self):
        return self.assign_node.subnode_source.hasShapeDictionaryExact()

    def hasShapeStrExact(self):
        return self.assign_node.subnode_source.hasShapeStrExact()

    def hasShapeUnicodeExact(self):
        return self.assign_node.subnode_source.hasShapeUnicodeExact()

    def hasShapeStrOrUnicodeExact(self):
        return self.assign_node.subnode_source.hasShapeStrOrUnicodeExact()

    def hasShapeBytesExact(self):
        return self.assign_node.subnode_source.hasShapeBytesExact()

    def hasShapeTypeExact(self):
        return self.assign_node.subnode_source.hasShapeTypeExact()

    def hasShapeBoolExact(self):
        return self.assign_node.subnode_source.hasShapeBoolExact()

    def getTruthValue(self):
        return self.assign_node.subnode_source.getTruthValue()

    def getComparisonValue(self):
        return self.assign_node.subnode_source.getComparisonValue()

    def getExpectedValue(self):
        return self.assign_node.subnode_source.getExpectedValue()

    def getAttributeNode(self):
        return self.assign_node.subnode_source

    def getAttributeNodeTrusted(self):
        source_node = self.assign_node.subnode_source

        if source_node.hasShapeTrustedAttributes():
            return source_node
        else:
            return None

    def getIterationSourceNode(self):
        return self.assign_node.subnode_source

    def getDictInValue(self, key):
        return self.assign_node.subnode_source.getExpressionDictInConstant(key)

    def inhibitsClassScopeForwardPropagation(self):
        return self.assign_node.subnode_source.mayHaveSideEffects()


class ValueTraceAssign(ValueTraceSinglePreviousMixin, ValueTraceAssignBase):
    __slots__ = ("previous",)

    @counted_init
    def __init__(self, owner, assign_node, previous):
        # For performance reasons, we don't do super init, but duplicate it here.
        # pylint: disable=super-init-not-called

        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

        self.previous = previous
        self.assign_node = assign_node


class ValueTraceAssignUnescapable(ValueTraceAssign):
    @staticmethod
    def isTraceThatNeedsEscape():
        return False

    def getAttributeNodeVeryTrusted(self):
        if self.assign_node.hasVeryTrustedValue():
            return self.assign_node.subnode_source
        else:
            return None

    def getAttributeNodeVeryTrustedMatching(self, visited):
        return self.getAttributeNodeVeryTrusted()

    def getReplacementNode(self, usage):
        if self.assign_node.hasVeryTrustedValue():
            very_trusted_node = self.assign_node.subnode_source

            if (
                not usage.isExpressionTempVariableRef()
                or not very_trusted_node.isExpressionImportModule()
            ):
                return very_trusted_node.makeClone()

        return None


class ValueTraceAssignStartVeryTrusted(ValueTraceAssignBase):
    """Very trusted value at the start of a trace collection."""

    __slots__ = ()

    @counted_init
    def __init__(self, owner, assign_node):
        # For performance reasons, we don't do super init, but duplicate it here.
        # pylint: disable=super-init-not-called

        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

        self.assign_node = assign_node

    @staticmethod
    def isTraceThatNeedsEscape():
        return False

    def isUsingTrace(self):
        return self.usage_count

    @staticmethod
    def isWritingTrace():
        return False

    @staticmethod
    def isAssignTraceVeryTrusted():
        return True

    @staticmethod
    def isUnknownOrVeryTrustedTrace():
        return True

    def getAttributeNodeVeryTrusted(self):
        return self.assign_node.subnode_source

    def getAttributeNodeVeryTrustedMatching(self, visited):
        return self.assign_node.subnode_source

    def getReplacementNode(self, usage):
        return self.assign_node.subnode_source.makeClone()


class ValueTraceAssignVeryTrusted(ValueTraceAssignUnescapable):
    @staticmethod
    def isAssignTraceVeryTrusted():
        return True

    @staticmethod
    def isUnknownOrVeryTrustedTrace():
        return True


class ValueTraceAssignUnescapablePropagated(ValueTraceAssignUnescapable):
    """Assignment from value where it is not that escaping doesn't matter."""

    __slots__ = ("replacement",)

    @counted_init
    def __init__(self, owner, assign_node, previous, replacement):
        # For performance reasons, we don't do super init, but duplicate it here.
        # pylint: disable=super-init-not-called

        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

        self.previous = previous
        self.assign_node = assign_node

        self.replacement = replacement

    def getReplacementNode(self, usage):
        return self.replacement(usage)


class ValueTraceAssignTracked(ValueTraceAssign):
    """Assignment trace that records accessing nodes for delayed work."""

    # This one has many attributes, pylint: disable=too-many-instance-attributes

    __slots__ = ("usages", "releases", "dels")

    @counted_init
    def __init__(self, owner, assign_node, previous):
        # For performance reasons, we don't do super init, but duplicate it here.
        # pylint: disable=super-init-not-called

        self.owner = owner
        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

        self.previous = previous
        self.assign_node = assign_node

        self.usages = []
        self.releases = []
        self.dels = []

    def getReplacementNode(self, usage):
        if self.usages is not None:
            self.usages.append(usage)

        return None

    def onReleaseUsage(self, release_node):
        if self.releases is not None:
            self.releases.append(release_node)

    def onDelUsage(self, del_node):
        if self.dels is not None:
            self.dels.append(del_node)

    def clearTrackedNodes(self):
        self.usages = None
        self.releases = None
        self.dels = None


class ValueTraceMergeBase(ValueTraceBase):
    """Merge of two or more traces or start of loops."""

    # pylint: disable=I0021,abstract-method,literal-comparison

    __slots__ = ()

    def getPrevious(self):
        return self.previous

    def addNameUsage(self):  # pylint: disable=I0021,too-many-branches
        self.usage_count += 1
        self.name_usage_count += 1

        if self.name_usage_count <= 2:
            for previous in self.previous:
                previous.addNameUsage()

    def removeNameUsage(self):
        self.usage_count -= 1
        self.name_usage_count -= 1

        if self.name_usage_count < 2:
            for previous in self.previous:
                previous.removeNameUsage()

    def addUsage(self):
        self.usage_count += 1

        if self.usage_count is 1:
            for trace in self.previous:
                trace.addMergeUsage()

    def removeUsage(self):
        self.usage_count -= 1

        if self.usage_count is 0:
            for trace in self.previous:
                trace.removeMergeUsage()

    def addMergeUsage(self):
        self.addUsage()
        self.merge_usage_count += 1

    def removeMergeUsage(self):
        self.removeUsage()
        self.merge_usage_count -= 1

    def isUsingTrace(self):
        # Checking definite is enough, the merges, we shall see them as well.
        return self.usage_count

    def getExpectedValue(self):
        # All previous traces must agree on a value for it to be known, and
        # values are compared without running any user code.
        result = None
        result_available = False

        for previous in self.previous:
            expected_available, expected_value = previous.getExpectedValue()

            if not expected_available:
                return False, None

            if not result_available:
                result = expected_value
                result_available = True
            elif not compareConstants(result, expected_value):
                return False, None

        return result_available, result

    def getAttributeNodeVeryTrustedMatching(self, visited):
        if self in visited:
            return Ellipsis

        visited.add(self)
        result = Ellipsis

        try:
            for previous in self.previous:
                previous = previous.getAttributeNodeVeryTrustedMatching(visited)

                if previous is Ellipsis:
                    continue

                if previous is None:
                    return None

                if result is Ellipsis:
                    result = previous
                elif result is not previous:
                    return None
        finally:
            visited.remove(self)

        if result is Ellipsis:
            return None

        return result

    def getAttributeNode(self):
        return self.getAttributeNodeVeryTrustedMatching(set())

    def getAttributeNodeTrusted(self):
        return self.getAttributeNodeVeryTrustedMatching(set())

    def getAttributeNodeVeryTrusted(self):
        return self.getAttributeNodeVeryTrustedMatching(set())

    def getReplacementNode(self, usage):
        very_trusted_node = self.getAttributeNodeVeryTrustedMatching(set())
        if very_trusted_node is not None and (
            not usage.isExpressionTempVariableRef()
            or not very_trusted_node.isExpressionImportModule()
        ):
            return very_trusted_node.makeClone()

        return None


class MustHaveValueQueryContext(object):
    """State of a single 'mustHaveValue' query.

    Merges that involve loop traces cannot cache their answer on the trace
    itself, because loop traces only become final when the loop analysis
    completes. Within a single query though, the trace graph does not change,
    so answers can be cached to avoid exponential revisits of shared merge
    traces.

    Even when an active loop trace assumes itself to have a value, answers
    can be shared within the query: all callers combine them by short-circuit
    conjunction, so a negative answer to any outstanding assumption fails the
    whole query. In that case, discard all answers that may have depended on
    an optimistic assumption.
    """

    __slots__ = ("cache",)

    def __init__(self):
        self.cache = {}


class UnchangedResumeTraceQueryContext(object):
    """State of a single 'isUnchangedResumeTrace' query.

    Merge traces form a shared graph, and without caching answers, visiting
    all paths through it can take exponential time. Within a single query,
    the trace graph does not change, so answers can be cached to avoid
    revisiting shared merge traces.
    """

    __slots__ = ("cache",)

    def __init__(self):
        self.cache = {}


# States of the "must have value" decision of a merge trace. The values are
# interned small integers, so identity comparisons are intentional.
#
#   0 - unknown
#   1 - not loop dependent
#   2 - loop dependent
#   3 - must have value
#   4 - must not have value
#
# pylint: disable=literal-comparison


class ValueTraceMergeMethodsMixin(object):
    """Mixin with merge trace decision methods."""

    # Mixins are not allowed to specify slots, pylint: disable=assigning-non-slot
    __slots__ = ()

    def __repr__(self):
        return "<%s of %s>" % (self.__class__.__name__, self.previous)

    def extendPreviousTraces(self, result, seen):
        for previous in self.previous:
            if previous not in seen:
                seen.add(previous)
                result.append(previous)

    def getTypeShape(self):
        type_shape_found = None

        for trace in self.previous:
            type_shape = trace.getTypeShape()

            if type_shape is tshape_unknown:
                return tshape_unknown

            if type_shape_found is None:
                type_shape_found = type_shape
            elif type_shape is not type_shape_found:
                # TODO: Find the lowest common denominator.
                return tshape_unknown

        return type_shape_found

    def getReleaseEscape(self):
        release_escape_found = None

        for trace in self.previous:
            release_escape = trace.getReleaseEscape()

            if release_escape is ControlFlowDescriptionFullEscape:
                return ControlFlowDescriptionFullEscape

            if release_escape_found is None:
                release_escape_found = release_escape
            elif release_escape is not release_escape_found:
                # TODO: Find the lowest common denominator.
                return ControlFlowDescriptionFullEscape

        return release_escape_found

    @staticmethod
    def isMergeTrace():
        return True

    @staticmethod
    def isPlainMergeTrace():
        return True

    def isUsingTrace(self):
        # Checking definite is enough, the merges, we shall see them as well.
        return self.usage_count

    @staticmethod
    def isWritingTrace():
        return False

    def compareValueTrace(self, other):
        if type(other) is not type(self):
            return False

        if len(self.previous) != len(other.previous):
            return False

        for a, b in zip(self.previous, other.previous):
            if not a.compareValueTrace(b):
                return False

        return True

    def isUnchangedResumeTrace(self, loop_entry_trace, context):
        cached = context.cache.get(self)

        if cached is not None:
            return cached

        result = True

        for previous in self.previous:
            if not previous.isUnchangedResumeTrace(loop_entry_trace, context):
                result = False
                break

        context.cache[self] = result

        return result

    def isLoopDependent(self):
        state = self.must_have_value_state

        if state is 0:  # unknown
            state = 1  # not loop dependent

            for previous in self.previous:
                if previous.isLoopDependent():
                    state = 2  # loop dependent
                    break

            self.must_have_value_state = state

        return state is 2  # loop dependent

    def mustHaveValue(self, context=None):
        state = self.must_have_value_state

        if state is 3:  # must have value
            return True

        if state is 4:  # must not have value
            return False

        loop_dependent = self.isLoopDependent()

        if loop_dependent:
            if context is None:
                context = MustHaveValueQueryContext()
            else:
                cached = context.cache.get(self)

                if cached is not None:
                    return cached

        result = True

        for previous in self.previous:
            if not previous.mustHaveValue(context):
                result = False
                break

        if not loop_dependent:
            self.must_have_value_state = (
                3 if result else 4  # must have value / must not have value
            )
        else:
            context.cache[self] = result

        return result

    def mustNotHaveValue(self):
        for previous in self.previous:
            if not previous.mustNotHaveValue():
                return False

        return True

    def hasShapeListExact(self):
        for previous in self.previous:
            if not previous.hasShapeListExact():
                return False

        return True

    def hasShapeDictionaryExact(self):
        for previous in self.previous:
            if not previous.hasShapeDictionaryExact():
                return False

        return True

    def getTruthValue(self):
        previous_iter = iter(self.previous)
        result = next(previous_iter).getTruthValue()

        if result is None:
            return None

        for previous in previous_iter:
            if previous.getTruthValue() is not result:
                return None

        return result

    @staticmethod
    def getComparisonValue():
        # TODO: Support multiple values as candidates, e.g. both 1, 3 could be compared to 2, for
        # now we are delaying that.
        return False, None


class ValueTraceMerge(ValueTraceMergeMethodsMixin, ValueTraceMergeBase):
    """Merge of two or more traces.

    Happens at the end of conditional blocks. This is "phi" in
    SSA theory. Also used for merging multiple "return", "break" or
    "continue" exits.
    """

    __slots__ = ("previous", "must_have_value_state")

    @counted_init
    def __init__(self, traces):
        traces = tuple(traces)

        self.owner = traces[0].owner
        self.previous = traces

        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0
        self.must_have_value_state = 0  # unknown


# pylint: enable=literal-comparison


class ValueTraceLoop(ValueTraceMergeBase):
    """Loop value trace.

    Combines the value from before the loop with the loop resume traces.
    Type shapes may still be incomplete while the loop analysis is running,
    and the resume traces are only attached after the loop body was traced.
    """

    # This one has many attributes, pylint: disable=too-many-instance-attributes
    __slots__ = (
        "loop_node",
        "previous",
        "type_shapes",
        "type_shape",
        "shapes_incomplete",
        "value_identity_stable",
        "must_have_value",
        "analysis_complete",
        "recursion",
    )

    @counted_init
    def __init__(
        self,
        loop_node,
        previous,
        type_shapes,
        shapes_incomplete,
        value_identity_stable,
        must_have_value,
    ):
        # For performance reasons, we don't do super init, but duplicate it here.
        self.owner = previous.owner

        # Note: That previous is being added to later, we will learn about more.
        self.previous = (previous,)

        self.usage_count = 0
        self.name_usage_count = 0
        self.merge_usage_count = 0

        self.loop_node = loop_node
        self.type_shapes = type_shapes
        self.type_shape = None
        self.shapes_incomplete = shapes_incomplete
        self.value_identity_stable = value_identity_stable
        self.must_have_value = must_have_value

        # Loop continue traces are only known after the loop body was fully
        # traced, until then value decisions for this trace must be
        # conservative.
        self.analysis_complete = False

        self.recursion = False

    def __repr__(self):
        return "<%s shapes %s of %s>" % (
            self.__class__.__name__,
            self.type_shapes,
            self.owner.getCodeName(),
        )

    @staticmethod
    def isLoopTrace():
        return True

    @staticmethod
    def isLoopDependent():
        return True

    @staticmethod
    def isUsingTrace():
        return True

    @staticmethod
    def isWritingTrace():
        return False

    def compareValueTrace(self, other):
        return other.isLoopTrace() and self.loop_node is other.loop_node

    def emitShapeAlternativesForLoop(self, emit, loop_node):
        # For our own loop, we can contribute the known shape alternatives, but
        # for a foreign loop we must stay conservative. This has to be identical
        # for the incomplete and complete shape state, otherwise the shape of a
        # variable would toggle when a foreign loop transitions between them,
        # which would prevent convergence.
        if self.loop_node is loop_node:
            self.getTypeShape().emitAlternatives(emit)
        else:
            emit(tshape_unknown)

    def getTypeShape(self):
        if self.type_shape is None:
            if self.shapes_incomplete:
                self.type_shape = ShapeLoopInitialAlternative(self.type_shapes)
            elif len(self.type_shapes) > 1:
                self.type_shape = ShapeLoopCompleteAlternative(self.type_shapes)
            else:
                self.type_shape = next(iter(self.type_shapes))

        return self.type_shape

    def isAnalysisComplete(self):
        return self.analysis_complete

    def isValueIdentityStable(self):
        return self.value_identity_stable

    def getAttributeNodeVeryTrustedMatching(self, visited):
        if not self.isAnalysisComplete() and not self.isValueIdentityStable():
            return None

        return ValueTraceMergeBase.getAttributeNodeVeryTrustedMatching(self, visited)

    def markLoopTraceComplete(self):
        self.analysis_complete = True

    def addLoopContinueTraces(self, continue_traces):
        self.previous += tuple(continue_traces)

        # Usage of the loop trace has been propagated to the continue traces
        # known at the time. Late attached continue traces only need to catch
        # up when the loop trace is actually in use, otherwise the versions
        # would be marked as used, e.g. preventing dead assignment removal.
        if self.usage_count:
            for previous in continue_traces:
                previous.addMergeUsage()

        self.analysis_complete = True

    @staticmethod
    def getReleaseEscape():
        # TODO: May consider the shapes for better result
        return ControlFlowDescriptionFullEscape

    def mustHaveValue(self, context=None):
        # A stable value identity means the loop paths do not rebind the
        # variable, so the value from before the loop is what is seen on
        # every iteration, and only that entry trace needs to answer.
        if self.value_identity_stable:
            return self.previous[0].mustHaveValue(context)

        # Without complete loop analysis, the loop may still delete or assign
        # the variable. The answer from the previous pass is used then, so
        # that in-loop decisions match the code generation.
        if not self.analysis_complete:
            return self.must_have_value

        # To handle recursion, we lie to ourselves.
        if self.recursion:
            return True

        if context is None:
            context = MustHaveValueQueryContext()
        else:
            cached = context.cache.get(self)

            if cached is not None:
                return cached

        self.recursion = True

        for previous in self.previous:
            if not previous.mustHaveValue(context):
                context.cache.clear()
                context.cache[self] = False
                self.recursion = False
                return False

        context.cache[self] = True
        self.recursion = False
        return True

    @staticmethod
    def mustNotHaveValue():
        return False

    # Incomplete loop alternatives still describe only the observed paths,
    # not every value that a later iteration may receive.
    def hasShapeListExact(self):
        return not self.shapes_incomplete and self.type_shapes == _only_list_shape

    def hasShapeDictionaryExact(self):
        return not self.shapes_incomplete and self.type_shapes == _only_dict_shape

    def hasShapeStrExact(self):
        return not self.shapes_incomplete and self.type_shapes == _only_str_shape

    def hasShapeUnicodeExact(self):
        return not self.shapes_incomplete and self.type_shapes == _only_unicode_shape

    if str is bytes:

        def hasShapeStrOrUnicodeExact(self):
            return not self.shapes_incomplete and self.type_shapes in (
                _only_str_shape,
                _only_unicode_shape,
                _str_plus_unicode_shape,
            )

    else:

        hasShapeStrOrUnicodeExact = hasShapeUnicodeExact

    def hasShapeBytesExact(self):
        return not self.shapes_incomplete and self.type_shapes == _only_bytes_shape

    def hasShapeTypeExact(self):
        return not self.shapes_incomplete and self.type_shapes == _only_type_shape

    def hasShapeBoolExact(self):
        return not self.shapes_incomplete and self.type_shapes == _only_bool_shape


_only_list_shape = frozenset((tshape_list,))
_only_dict_shape = frozenset((tshape_dict,))
_only_str_shape = frozenset((tshape_str,))
_only_unicode_shape = frozenset((tshape_unicode,))
_str_plus_unicode_shape = frozenset((tshape_unicode, tshape_str))
_only_bytes_shape = frozenset((tshape_bytes,))
_only_type_shape = frozenset((tshape_type,))
_only_bool_shape = frozenset((tshape_bool,))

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
