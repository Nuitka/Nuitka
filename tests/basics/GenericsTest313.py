#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Generic tests for Python 3.13+ type parameter defaults and error paths."""

import sys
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


__X = "global_priv_X"
__Y = "global_priv_Y"


class OuterPrivDefaultsAndLambda:
    __X = "outer_priv_X"
    __Y = "outer_priv_Y"

    class __Inner[__T: __X = __Y, __U = list[__T], *__Ts = *tuple[__T, ...]](
        KwLambdaBase, lam=lambda: (__T, __X)
    ):
        y = __T


opd_inner = OuterPrivDefaultsAndLambda._OuterPrivDefaultsAndLambda__Inner
opd_t, opd_u, opd_ts = opd_inner.__type_params__
print(
    "OuterPrivDefaultsAndLambda:",
    opd_t.__bound__,
    opd_t.__default__,
    opd_u.__default__ == list[opd_t],
    opd_u.__default__.__args__[0] is opd_t,
    opd_ts.__default__.__args__[0] is opd_t,
    opd_inner.saved_kw["lam"]() == (opd_t, "global_priv_X"),
    opd_inner.y is opd_t,
)


CompX = ("global_CompX",)
CompT = ("global_CompT",)


class ClassDeferredComprehensionsAndLambda:
    CompX = ("class_CompX",)
    CompT = ("class_CompT",)

    type A_list_iter = [i for i in CompX]
    type A_list_body = [CompX for _ in (1,)]
    type A_set_iter = {i for i in CompX}
    type A_set_body = {CompX for _ in (1,)}
    type A_dict = {i: CompX for i in CompX}
    type A_gen_iter = tuple(i for i in CompX)
    type A_gen_body = tuple(CompX for _ in (1,))
    type A_tp_iter[CompT] = [i for i in CompT]
    type A_tp_body[CompT] = [CompT for _ in (1,)]
    type A_lam[CompT] = (lambda: CompT)()

    x_iter: [i for i in CompX]
    x_body: [CompX for _ in (1,)]


print(
    "ClassDeferredComprehensionsAndLambda:",
    ClassDeferredComprehensionsAndLambda.A_list_iter.__value__,
    ClassDeferredComprehensionsAndLambda.A_list_body.__value__,
    ClassDeferredComprehensionsAndLambda.A_set_iter.__value__,
    ClassDeferredComprehensionsAndLambda.A_set_body.__value__,
    ClassDeferredComprehensionsAndLambda.A_dict.__value__,
    ClassDeferredComprehensionsAndLambda.A_gen_iter.__value__,
    ClassDeferredComprehensionsAndLambda.A_gen_body.__value__,
    ClassDeferredComprehensionsAndLambda.A_tp_iter.__value__,
    ClassDeferredComprehensionsAndLambda.A_tp_body.__value__
    == [ClassDeferredComprehensionsAndLambda.A_tp_body.__type_params__[0]],
    ClassDeferredComprehensionsAndLambda.A_lam.__value__
    is ClassDeferredComprehensionsAndLambda.A_lam.__type_params__[0],
    ClassDeferredComprehensionsAndLambda.__annotations__,
)


class ClassAttrShadowDefaults:
    DefT = int

    def m[DefT, U = list[DefT]](self):
        return DefT

    type A[DefT, U = list[DefT], *Ts = *tuple[DefT, ...]] = tuple[DefT, U, *Ts]


print(
    "ClassAttrShadowDefaults:",
    ClassAttrShadowDefaults.m.__type_params__[1].__default__,
    ClassAttrShadowDefaults().m() is ClassAttrShadowDefaults.m.__type_params__[0],
    ClassAttrShadowDefaults.A.__type_params__[1].__default__,
    ClassAttrShadowDefaults.A.__type_params__[2].__default__,
    ClassAttrShadowDefaults.A.__value__,
)


if sys.version_info >= (3, 14):
    import annotationlib
    import inspect

    class Pep749DefaultsTv[
        T = list[int],
        U = UndefDefault,
        *Ts = *tuple[int, str],
    ]:
        pass

    class Pep749DefaultsDep[T, *Us = *tuple[T, ...]]:
        pass

    class Pep749DefaultsUndefTvt[*Vs = *tuple[UndefTvt, ...]]:
        pass

    class Pep749DefaultsPs[
        **P = [int, str],
        **Q = [UndefPs],
    ]:
        pass

    def checkDefaultEval(label, fn, check_value=True):
        try:
            sig = str(inspect.signature(fn))
        except ValueError as e:
            # CPython 3.14.0 through 3.14.6 reject the hidden '.format' parameter
            # name of compiler-generated evaluators here, see gh-151665.
            sig = "ValueError: %s" % (e,)

        defaults = fn.__defaults__
        if check_value:
            val0 = fn()
            val1 = fn(annotationlib.Format.VALUE)
            val_call = annotationlib.call_evaluate_function(
                fn, annotationlib.Format.VALUE
            )
            val_info = (val0 == val1 == val_call, repr(val0))
        else:
            val_info = "skipped"

        try:
            fn(3)
            fmt3 = "no-error"
        except NotImplementedError:
            fmt3 = "NotImplementedError"

        fwd = repr(
            annotationlib.call_evaluate_function(fn, annotationlib.Format.FORWARDREF)
        )
        as_str = annotationlib.call_evaluate_function(fn, annotationlib.Format.STRING)
        print(
            "pep749 default:",
            label,
            fn.__name__,
            fn.__qualname__,
            sig,
            defaults,
            fmt3,
            val_info,
            fwd,
            repr(as_str),
        )

    for label, tp, check_val in (
        ("T", Pep749DefaultsTv.__type_params__[0], True),
        ("U_undef", Pep749DefaultsTv.__type_params__[1], False),
        ("Ts_const", Pep749DefaultsTv.__type_params__[2], True),
        ("Us_dep", Pep749DefaultsDep.__type_params__[1], True),
        ("Vs_undef", Pep749DefaultsUndefTvt.__type_params__[0], False),
        ("P", Pep749DefaultsPs.__type_params__[0], True),
        ("Q_undef", Pep749DefaultsPs.__type_params__[1], False),
        ("cls_ns_T", ClassNamespaceDefault.Alias.__type_params__[0], True),
        ("cls_ns_Ts", ClassNamespaceDefault.Alias.__type_params__[1], True),
        ("cls_ns_P", ClassNamespaceDefault.ParamAlias.__type_params__[0], True),
        ("cls_shadow_U", ClassAttrShadowDefaults.A.__type_params__[1], True),
        ("cls_shadow_Ts", ClassAttrShadowDefaults.A.__type_params__[2], True),
    ):
        checkDefaultEval(label, tp.evaluate_default, check_value=check_val)

    for label, cls in (
        ("too_many", TooManyStarredTupleDefault),
        ("empty", EmptyStarredTupleDefault),
        ("non_iterable", NonIterableStarredTupleDefault),
    ):
        fn = cls.__type_params__[0].evaluate_default
        for fmt in (
            annotationlib.Format.VALUE,
            annotationlib.Format.FORWARDREF,
            annotationlib.Format.STRING,
        ):
            try:
                res = repr(annotationlib.call_evaluate_function(fn, fmt))
            except Exception as exc:
                res = (type(exc).__name__, str(exc))
            print("pep749 invalid starred:", label, fmt.name, res)

    StarVarX = (int,)
    StarVarY = (str,)

    class StarDirectTuple1[*Ts = *(StarVarX,)]:
        pass

    class StarDirectList1[*Ts = *[StarVarX]]:
        pass

    class StarDirectSet1[*Ts = *{StarVarX}]:
        pass

    class StarDirectNested[*Ts = *(*StarVarX,)]:
        pass

    class StarDirectTwo[*Ts = *(StarVarX, StarVarY)]:
        pass

    class StarDirectUndefTuple[*Ts = *(UndefStarVar,)]:
        pass

    class StarDirectUndefList[*Ts = *[UndefStarVar]]:
        pass

    for label, cls in (
        ("tuple1", StarDirectTuple1),
        ("list1", StarDirectList1),
        ("set1", StarDirectSet1),
        ("nested", StarDirectNested),
        ("two", StarDirectTwo),
        ("undef_tuple", StarDirectUndefTuple),
        ("undef_list", StarDirectUndefList),
    ):
        fn = cls.__type_params__[0].evaluate_default
        for fmt in (
            annotationlib.Format.VALUE,
            annotationlib.Format.FORWARDREF,
            annotationlib.Format.STRING,
        ):
            try:
                res = repr(annotationlib.call_evaluate_function(fn, fmt))
            except Exception as exc:
                res = (type(exc).__name__, str(exc))
            print("pep749 direct starred:", label, fmt.name, res)

    a_list_fn = ClassDeferredComprehensionsAndLambda.A_list_iter.evaluate_value
    print(
        "pep749 force_c class comp:",
        annotationlib.call_evaluate_function(a_list_fn, annotationlib.Format.VALUE),
        annotationlib.call_evaluate_function(
            a_list_fn, annotationlib.Format.FORWARDREF
        ),
        isinstance(
            annotationlib.call_evaluate_function(
                a_list_fn, annotationlib.Format.STRING
            ),
            str,
        ),
    )

    class QualClassLambdas:
        type ClsLam = lambda: 1
        type ClsGenLam[T] = lambda: T
        type __PrivGenLam[T] = lambda: T

        class Inner[T: (lambda: 1), U = (lambda: 2)]:
            pass

        class __PrivInner[T: (lambda: 1)]:
            x: lambda: 1

        def __privMethod[T](self, x: lambda: T):
            return x

    class OuterGenQual[T]:
        type InnerGenLam[U] = lambda: (T, U)

        def method[U](self, a: lambda: (T, U)):
            return a

    print(
        "class nested lambda qualnames:",
        QualClassLambdas.ClsLam.__value__.__qualname__,
        QualClassLambdas.ClsGenLam.__value__.__qualname__,
        QualClassLambdas._QualClassLambdas__PrivGenLam.__value__.__qualname__,
        QualClassLambdas.Inner.__type_params__[0].__bound__.__qualname__,
        QualClassLambdas.Inner.__type_params__[1].__default__.__qualname__,
        QualClassLambdas._QualClassLambdas__PrivInner.__type_params__[
            0
        ].__bound__.__qualname__,
        QualClassLambdas._QualClassLambdas__PrivInner.__annotations__["x"].__qualname__,
        QualClassLambdas._QualClassLambdas__privMethod.__annotations__[
            "x"
        ].__qualname__,
        OuterGenQual.InnerGenLam.__value__.__qualname__,
        OuterGenQual.method.__annotations__["a"].__qualname__,
    )

    class SuperLamBase:
        def hello(self):
            return "SuperLamBase.hello"

    class SuperLamSub(SuperLamBase):
        type AliasLam = lambda self: super().hello()

        class Inner[
            T: (lambda self: super().hello()),
            U = (lambda self: super().hello()),
        ]:
            pass

        def method(self, x: lambda self: super().hello()):
            return x(self)

        ann_lam: lambda self: super().hello()

    super_sub = SuperLamSub()
    print(
        "super in deferred lambdas:",
        SuperLamSub.AliasLam.__value__(super_sub),
        annotationlib.call_evaluate_function(
            SuperLamSub.AliasLam.evaluate_value, annotationlib.Format.FORWARDREF
        )(super_sub),
        annotationlib.call_evaluate_function(
            SuperLamSub.AliasLam.evaluate_value, annotationlib.Format.STRING
        ),
        SuperLamSub.Inner.__type_params__[0].__bound__(super_sub),
        SuperLamSub.Inner.__type_params__[1].__default__(super_sub),
        SuperLamSub.method.__annotations__["x"](super_sub),
        SuperLamSub.__annotations__["ann_lam"](super_sub),
        annotationlib.get_annotations(
            SuperLamSub, format=annotationlib.Format.FORWARDREF
        )["ann_lam"](super_sub),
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
