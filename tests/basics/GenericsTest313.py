#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Generic tests for Python 3.13+ type parameter defaults and error paths."""

from typing import Callable, NoDefault

print("Generic class with defaulted TypeVar after TypeVarTuple:")

try:

    class InvalidDefaultAfterTypeVarTuple[*Ts, T = int]:
        pass

    print("unexpectedly created:", InvalidDefaultAfterTypeVarTuple)
except Exception as e:
    print("caught:", type(e).__name__, e)


print("Generic class with valid TypeVar default:")


class ValidTypeVarDefault[T = int]:
    pass


print(
    "valid:",
    ValidTypeVarDefault.__type_params__,
    ValidTypeVarDefault.__type_params__[0].__default__,
)

print("Testing TypeVar, TypeVarTuple, and ParamSpec defaults (PEP 696):")


def makeTracker(label, value):
    events.append(label)
    return value


events = []


class LazyDefaultsClass[
    T = makeTracker("class_T", int),
    U = None,
    V: (int, str) = makeTracker("class_V", str),
    *Ts = *makeTracker("class_Ts", tuple[int, str]),
]:
    pass


class LazyParamSpecClass[
    T = makeTracker("ps_T", float),
    **P = [makeTracker("ps_P", int), str],
]:
    pass


def lazyDefaultsFunc[
    T: int = makeTracker("func_T", bool),
    **P = [makeTracker("func_P", str)],
    *Ts = *makeTracker("func_Ts", tuple[bytes, ...]),
](
    x: T,
) -> T:
    return x


type LazyDefaultsAlias[
    T = makeTracker("alias_T", int),
    **P = ...,
    *Ts = *makeTracker("alias_Ts", tuple[int, ...]),
] = tuple[T, Callable[P, None], *Ts]


print("events after definitions (must be empty):", events)

for label, obj in (
    ("LazyDefaultsClass", LazyDefaultsClass),
    ("LazyParamSpecClass", LazyParamSpecClass),
    ("lazyDefaultsFunc", lazyDefaultsFunc),
    ("LazyDefaultsAlias", LazyDefaultsAlias),
):
    for tp in obj.__type_params__:
        print(label, type(tp).__name__, tp, "has_default:", tp.has_default())
        print("  __default__:", repr(tp.__default__))

print("events after accessing __default__:", events)


class NoDefaultsClass[T, *Ts]:
    pass


class NoDefaultParamSpecClass[**P]:
    pass


for tp in NoDefaultsClass.__type_params__ + NoDefaultParamSpecClass.__type_params__:
    print(
        "no default:",
        type(tp).__name__,
        tp,
        tp.has_default(),
        tp.__default__ is NoDefault,
    )


print("Testing forward references in defaults:")


class ForwardRefDefaults[
    T = DefinedLaterA,
    *Ts = *tuple[DefinedLaterA, DefinedLaterB],
]:
    pass


class ForwardRefParamSpec[**P = [DefinedLaterA, DefinedLaterB]]:
    pass


class DefinedLaterA:
    pass


class DefinedLaterB:
    pass


print(
    "ForwardRefDefaults:",
    ForwardRefDefaults.__type_params__[0].__default__,
    ForwardRefDefaults.__type_params__[1].__default__,
)
print(
    "ForwardRefParamSpec:",
    ForwardRefParamSpec.__type_params__[0].__default__,
)


print("Testing undefined names in defaults (lazy NameError):")


type UndefinedDefaults[
    T = NeverDefinedT,
    **P = [NeverDefinedP],
    *Ts = *tuple[NeverDefinedTs],
] = tuple[T, *Ts]


for tp in UndefinedDefaults.__type_params__:
    try:
        _ = tp.__default__
        print("unexpectedly resolved:", tp)
    except Exception as e:
        print("lazy NameError:", type(tp).__name__, type(e).__name__, e)


print("Testing TypeVarTuple non-starred and invalid starred defaults:")


class NonStarredTupleDefault[*Ts = int]:
    pass


class TooManyStarredTupleDefault[*Ts = *(1, 2)]:
    pass


class EmptyStarredTupleDefault[*Ts = *()]:
    pass


class NonIterableStarredTupleDefault[*Ts = *42]:
    pass


print("NonStarredTupleDefault:", NonStarredTupleDefault.__type_params__[0].__default__)

for label, cls in (
    ("too_many", TooManyStarredTupleDefault),
    ("empty", EmptyStarredTupleDefault),
    ("non_iterable", NonIterableStarredTupleDefault),
):
    try:
        _ = cls.__type_params__[0].__default__
        print("unexpectedly resolved:", label)
    except Exception as e:
        print("starred error:", label, type(e).__name__, e)


print("Testing inter-parameter default reference and generic specialization:")


class DependentDefault[T, U = list[T]]:
    pass


print(
    "DependentDefault:",
    DependentDefault.__type_params__[1].__default__,
    DependentDefault.__type_params__[1].__default__.__args__[0]
    is DependentDefault.__type_params__[0],
    DependentDefault[int],
)


class ClassNamespaceDefault:
    LocalType = str

    type Alias[T = LocalType, *Ts = *tuple[LocalType, ...]] = tuple[T, *Ts]
    type ParamAlias[**P = [LocalType]] = Callable[P, LocalType]


print(
    "ClassNamespaceDefault:",
    ClassNamespaceDefault.Alias.__type_params__[0].__default__,
    ClassNamespaceDefault.Alias.__type_params__[1].__default__,
    ClassNamespaceDefault.ParamAlias.__type_params__[0].__default__,
)


print("Testing dependent and forward defaults in functions and aliases:")


def funcDependentDefault[T, U = list[T]](x: T, y: U) -> tuple[T, U]:
    return T, U


fdd_t, fdd_u = funcDependentDefault.__type_params__
print(
    "funcDependentDefault:",
    fdd_u.__default__ == list[fdd_t],
    fdd_u.__default__.__args__[0] is fdd_t,
    funcDependentDefault.__annotations__["x"] is fdd_t,
    funcDependentDefault.__annotations__["y"] is fdd_u,
    funcDependentDefault(1, 2) == (fdd_t, fdd_u),
)


type AliasDependentDefault[T, U = list[T]] = tuple[T, U]
add_t, add_u = AliasDependentDefault.__type_params__
print(
    "AliasDependentDefault:",
    add_u.__default__ == list[add_t],
    add_u.__default__.__args__[0] is add_t,
    AliasDependentDefault.__value__ == tuple[add_t, add_u],
)


def funcForwardDefault[T = list[U], U = int]():
    return T, U


ffd_t, ffd_u = funcForwardDefault.__type_params__
print(
    "funcForwardDefault:",
    ffd_t.__default__ == list[ffd_u],
    ffd_u.__default__ is int,
)


type AliasForwardDefault[T = list[U], U = int] = tuple[T, U]
afd_t, afd_u = AliasForwardDefault.__type_params__
print(
    "AliasForwardDefault:",
    afd_t.__default__ == list[afd_u],
    afd_u.__default__ is int,
    AliasForwardDefault.__value__ == tuple[afd_t, afd_u],
)


def funcSelfRefDefault[T: list[T] = list[T]]():
    return T


(fsr_t,) = funcSelfRefDefault.__type_params__
print(
    "funcSelfRefDefault:",
    fsr_t.__bound__ == list[fsr_t],
    fsr_t.__default__ == list[fsr_t],
)


type AliasSelfRefDefault[T: list[T] = list[T]] = tuple[T]
(asr_t,) = AliasSelfRefDefault.__type_params__
print(
    "AliasSelfRefDefault:",
    asr_t.__bound__ == list[asr_t],
    asr_t.__default__ == list[asr_t],
    AliasSelfRefDefault.__value__ == tuple[asr_t],
)


def funcTvtDependentDefault[T, *Ts = *tuple[T, ...]]():
    return T, Ts


ftvt_t, ftvt_ts = funcTvtDependentDefault.__type_params__
print("funcTvtDependentDefault:", ftvt_ts.__default__.__args__[0] is ftvt_t)


type AliasTvtDependentDefault[T, *Ts = *tuple[T, ...]] = tuple[T, *Ts]
atvt_t, atvt_ts = AliasTvtDependentDefault.__type_params__
print(
    "AliasTvtDependentDefault:",
    atvt_ts.__default__.__args__[0] is atvt_t,
    AliasTvtDependentDefault.__value__.__args__[0] is atvt_t,
)


class ClassNestedDependentDefaults[T, U = list[T]]:
    type NestedAlias[V = dict[T, U]] = tuple[T, U, V]

    def method[W = tuple[T, U]](self, w: W) -> tuple[T, U, W]:
        return T, U, W


cnd_t, cnd_u = ClassNestedDependentDefaults.__type_params__
(cnd_v,) = ClassNestedDependentDefaults.NestedAlias.__type_params__
(cnd_w,) = ClassNestedDependentDefaults.method.__type_params__
print(
    "ClassNestedDependentDefaults:",
    cnd_u.__default__ == list[cnd_t],
    cnd_v.__default__ == dict[cnd_t, cnd_u],
    ClassNestedDependentDefaults.NestedAlias.__value__ == tuple[cnd_t, cnd_u, cnd_v],
    cnd_w.__default__ == tuple[cnd_t, cnd_u],
    ClassNestedDependentDefaults().method(1) == (cnd_t, cnd_u, cnd_w),
)


class KwLambdaBase:
    def __init_subclass__(cls, **kwargs):
        cls.saved_kw = kwargs


class OuterClassShadowingKwLambda:
    T = "outer_class_T"

    class Inner[T](KwLambdaBase, kw=T, lam=lambda: T):
        pass


print(
    "OuterClassShadowingKwLambda:",
    OuterClassShadowingKwLambda.Inner.saved_kw["kw"],
    OuterClassShadowingKwLambda.Inner.saved_kw["lam"]()
    is OuterClassShadowingKwLambda.Inner.__type_params__[0],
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
