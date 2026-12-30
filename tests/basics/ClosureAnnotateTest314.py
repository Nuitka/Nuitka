#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Test Python 3.14 deferred annotations that use closure variables."""

import annotationlib
import typing


def displayDict(d):
    result = "{"
    first = True
    for key, value in sorted(d.items()):
        if not first:
            result += ","

        result += "%s: %s" % (repr(key), repr(value))
        first = False
    result += "}"

    return result


ModuleLevel = int


def makeFunctionAnnotation():
    Alias = int

    def inner(x: Alias) -> Alias:
        return x

    return inner


def makeClassAnnotation():
    Alias = str

    class Inner:
        y: Alias

    return Inner


def makeMethodAnnotation():
    Alias = float

    class Inner:
        def method(self, z: Alias) -> Alias:
            return z

    return Inner


def makeModuleLevelAnnotation():
    def inner(x: ModuleLevel) -> ModuleLevel:
        return x

    return inner


def makeTypeParameterClassAnnotation():
    class Inner[T]:
        value: T

        def method(self, item: T) -> T:
            return item

    return Inner


def makeTypeParameterFunctionAnnotation():
    def inner[T](item: T) -> T:
        return item

    return inner


def makeShadowedParameterAnnotation():
    format = int

    def inner(x: format) -> format:
        return x

    return inner


def makeSharedCellAnnotation():
    Alias = int

    def annotate_user(x: Alias) -> Alias:
        return x

    def compiled_user():
        return Alias

    # Rebinding must be visible to both, they share the cell.
    Alias = str

    return annotate_user, compiled_user


def makeTypeParameterNamedTuple():
    class Inner[T]:
        class NT(typing.NamedTuple):
            value: T

    return Inner


def makeClosureNamedTuple():
    Alias = int

    class NT(typing.NamedTuple):
        value: Alias

    return NT


class ClassNamespaceAnnotation:
    ModuleLevel = str
    annotation: ModuleLevel


def testExposedClassCell():
    cells = []

    class Meta(type):
        def __new__(mcls, name, bases, namespace):
            assert namespace["__classdictcell__"].cell_contents is namespace
            keys = list(namespace)
            assert keys.index("__classdictcell__") < keys.index("__classcell__")
            cells.append(namespace["__classcell__"])
            return type.__new__(mcls, name, bases, namespace)

    class Annotated(metaclass=Meta):
        Alias = int
        item: Alias

        def getClass(self):
            return __class__

    assert cells[0].cell_contents is Annotated
    cells[0].cell_contents = None
    assert Annotated().getClass() is None
    Annotated.Alias = str
    assert Annotated.__annotations__ == {"item": str}


testExposedClassCell()


class MetaReturningBuiltin(type):
    def __new__(mcls, name, bases, namespace):
        mcls.annotate = staticmethod(namespace["__annotate_func__"])
        return int


class BuiltinClassAnnotation(metaclass=MetaReturningBuiltin):
    Alias = int
    item: Alias


assert BuiltinClassAnnotation is int
assert annotationlib.call_annotate_function(
    MetaReturningBuiltin.annotate, annotationlib.Format.VALUE
) == {"item": int}


class MetaReturningNamespace(type):
    def __new__(mcls, name, bases, namespace):
        return namespace


class ConstantAnnotation(metaclass=MetaReturningNamespace):
    item: 42


assert ConstantAnnotation["__classdictcell__"].cell_contents is ConstantAnnotation


class NonTypeClassAnnotation(metaclass=MetaReturningNamespace):
    class_level = 7
    reference: class_level


def makeClassesInLoop():
    result = []

    for _ in range(2):

        class Inner:
            annotation: ModuleLevel

        result.append(Inner)

    return result


def callAnnotateForwardRef(annotate):
    return annotationlib.call_annotate_function(
        annotate,
        annotationlib.Format.FORWARDREF,
    )


print("Function closure:", displayDict(makeFunctionAnnotation().__annotations__))
print("Class closure:", displayDict(makeClassAnnotation().__annotations__))
print("Method closure:", displayDict(makeMethodAnnotation().method.__annotations__))
print("Module level:", displayDict(makeModuleLevelAnnotation().__annotations__))

print(
    "Class closure forwardref:",
    displayDict(callAnnotateForwardRef(makeClassAnnotation().__annotate__)),
)
print(
    "Method closure forwardref:",
    displayDict(callAnnotateForwardRef(makeMethodAnnotation().method.__annotate__)),
)

type_parameter_class = makeTypeParameterClassAnnotation()
type_parameter_function = makeTypeParameterFunctionAnnotation()

print("Type parameter class:", displayDict(type_parameter_class.__annotations__))
print(
    "Type parameter method:",
    displayDict(type_parameter_class.method.__annotations__),
)
print(
    "Type parameter function:",
    displayDict(type_parameter_function.__annotations__),
)
print(
    "Shadowed parameter:",
    displayDict(makeShadowedParameterAnnotation().__annotations__),
)

shared_annotate_user, shared_compiled_user = makeSharedCellAnnotation()

print("Shared cell compiled:", shared_compiled_user())
print(
    "Shared cell forwardref:",
    displayDict(
        annotationlib.call_annotate_function(
            shared_annotate_user.__annotate__,
            annotationlib.Format.FORWARDREF,
        )
    ),
)

type_parameter_named_tuple = makeTypeParameterNamedTuple()
closure_named_tuple = makeClosureNamedTuple()

print(
    "Type parameter NamedTuple:",
    displayDict(type_parameter_named_tuple.NT.__annotations__),
)
print(
    "Closure NamedTuple:",
    displayDict(closure_named_tuple.__annotations__),
)

print(
    "Class namespace:",
    displayDict(ClassNamespaceAnnotation.__annotations__),
)

loop_class_1, loop_class_2 = makeClassesInLoop()

print(
    "Class in loop:",
    displayDict(loop_class_1.__annotations__),
    displayDict(loop_class_2.__annotations__),
)
print(
    "Non-type metaclass:",
    displayDict(
        annotationlib.call_annotate_function(
            NonTypeClassAnnotation["__annotate_func__"], annotationlib.Format.VALUE
        )
    ),
)


def makeShadowedBuiltinsAndFStringAnnotation():
    vars = complex
    dir = bytearray
    str = set
    format = dict
    ascii = frozenset
    mapping = {"tag": "ok"}
    num = 7
    non_ascii = "\xe9"

    def inner(
        a: vars,
        b: dir,
        c: str,
        d: format,
        e: ascii,
        f_multi: f"v={num!s}/{non_ascii!a}",
        f_single: f"{num}",
        f_ascii: f"{non_ascii!a}",
        attr_val: mapping.get("tag"),
    ):
        return (a, b, c, d, e, f_multi, f_single, f_ascii, attr_val)

    return inner


print(
    "Closure shadowed builtins and f-strings:",
    displayDict(makeShadowedBuiltinsAndFStringAnnotation().__annotations__),
)

#     Python tests originally created or extracted from other peoples work. The
#     parts were too small to be protected.
#
#     Licensed under the Apache License, Version 2.0 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#        http://www.apache.org/licenses/LICENSE-2.0
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
