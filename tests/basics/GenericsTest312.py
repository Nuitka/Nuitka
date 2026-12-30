#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Generic tests, cover most important forms of them."""

# Tests are dirty on purpose.
#
# pylint: disable=redefined-outer-name,used-before-assignment

import sys
from typing import (
    Callable,
    ParamSpec,
    TypeAliasType,
    TypeVar,
    TypeVarTuple,
    get_type_hints,
)


def someGenericFunction[T]():
    print("hello", T)


someGenericFunction()

# Verify the name didn't leak.
try:
    print(T)
except NameError:
    print("not found")

T = 1


def someGenericFunctionShadowingGlobal[T]():
    print(T)


someGenericFunctionShadowingGlobal()
print(T)


print("Function in a class with private name")


class someClassWithPrivateArgumentNames:
    def f(self, *, __kw: 1):
        pass


print(someClassWithPrivateArgumentNames.f.__annotations__)


def simpleExample[T](test: T) -> T:
    print(test)
    return test


simpleExample(42)

try:
    print(T)
except NameError:
    print("good")

try:

    def weirdExample[T](a: T = T):
        print(a)

except NameError as err:
    print(err)

try:

    def weirdExample[*Ts](a: Ts = Ts):
        print(a)

except NameError as err:
    print(err)

try:

    def weirdExample[**P](a: P = P):
        print(a)

except NameError as err:
    print(err)


try:

    async def asyncExample[T, *Ts, **P](a: T, b: Ts, c: P) -> T | Ts | P:
        print(a, b, c)
        print(T, Ts, P)

    # This is a little cheat to await it without using asyncio
    try:
        asyncExample(1, 2, 3).send(None)
    except StopIteration:
        print("Awaited function")
except NameError as err:
    print(err)


class TypeParams[T, *Ts, **P]:
    saved = (T, Ts, P)


print(TypeParams.__type_params__)
print(tuple(a is b for a, b in zip(TypeParams.__type_params__, TypeParams.saved)))
print(TypeParams.__bases__)
print(TypeParams.__orig_bases__)


def functionTypeParams[T, *Ts, **P]():
    pass


async def asyncFunctionTypeParams[T, *Ts, **P]():
    pass


async def asyncGenTypeParams[T, *Ts, **P]():
    pass


print(functionTypeParams, functionTypeParams.__type_params__)
print(asyncFunctionTypeParams, asyncFunctionTypeParams.__type_params__)
print(asyncGenTypeParams, asyncGenTypeParams.__type_params__)


class EnclosingScope[T, *Ts, **P]:
    def method(self):
        print("Type variables in enclosing scope:", T, Ts, P)
        return T, Ts, P


print("Stole from class:", EnclosingScope().method())

print(
    "Type variables in class dict:",
    "T" in EnclosingScope.__dict__,
    "Ts" in EnclosingScope.__dict__,
    "P" in EnclosingScope.__dict__,
)


class TypeVariablesInBases[T](list[T]):
    pass


print("Type variables in bases:", TypeVariablesInBases.__orig_bases__)


def sideEffect():
    print("Side effect")
    return 42


def usingBound[T: str, UnionT: str | int, Deferred: sideEffect()]():
    print("T.__bound__", T.__bound__)
    print("UnionT.__bound__", UnionT.__bound__)
    print("Deferred.__bound__", Deferred.__bound__)


print("Function with bound")
usingBound()

print("Class with bound")


class UsingBound[T: str, UnionT: str | int, Deferred: sideEffect()]:
    print("T.__bound__", T.__bound__)
    print("UnionT.__bound__", UnionT.__bound__)
    print("Deferred.__bound__", Deferred.__bound__)


def classTypeAliasInFunction():
    class Parent[A]:
        type TA1[B] = dict[A, B]

    print(
        "Type alias in class in function:",
        Parent.TA1.__parameters__,
        Parent.TA1.__value__,
    )


classTypeAliasInFunction()


def typeAliasInFunction():
    def outer[A]():
        type TA1[B] = dict[A, B]
        return TA1

    alias = outer()

    print(
        "Type alias in function:",
        alias.__parameters__,
        alias.__value__,
        outer.__type_params__,
    )


typeAliasInFunction()

print("Type alias in class with forward references")


class TypeAliasForwardReferences:
    type TA1 = dict[Later, int]
    type TA2[ValueT] = tuple[ValueT, Later]

    class Later:
        pass


print(TypeAliasForwardReferences.TA1.__value__)
print(TypeAliasForwardReferences.TA2.__value__)


def typeAliasInClassInFunction():
    class Local:
        type TA1 = list[Later]

        class Later:
            pass

    print("Type alias in class in function:", Local.TA1.__value__)


typeAliasInClassInFunction()

print("Type alias in class using class namespace")


class SkippedTypeAlias:
    value = 42

    if False:
        type Alias = int


assert SkippedTypeAlias.value == 42
assert "Alias" not in vars(SkippedTypeAlias)
assert "__classdictcell__" not in vars(SkippedTypeAlias)


class SkippedAliasNamespace(metaclass=lambda name, bases, namespace: namespace):
    if False:
        type Alias = int


assert "Alias" not in SkippedAliasNamespace
assert (
    SkippedAliasNamespace["__classdictcell__"].cell_contents["__qualname__"]
    == "SkippedAliasNamespace"
)


class TypeAliasClassNamespace:
    type TA1 = dict[Shadowed]

    Shadowed = str


print(TypeAliasClassNamespace.TA1.__value__)


class TypeAliasDeletedClassAttribute:
    type TA1 = dict[Deleted]

    Deleted = str


del TypeAliasDeletedClassAttribute.Deleted
Deleted = bytes
print(TypeAliasDeletedClassAttribute.TA1.__value__)

print("Type variable bound using class namespace")


class TypeVarBoundForwardReference:
    def someGenericMethod[ValueT: Later]():
        pass

    class Later:
        pass


print(TypeVarBoundForwardReference.someGenericMethod.__type_params__[0].__bound__)

print("Type variable constraints")


def usingConstraints[T: (str, int), Deferred: (sideEffect(),)]():
    print("T.__constraints__", T.__constraints__)
    print("T.__bound__", T.__bound__)
    print("Deferred.__constraints__", Deferred.__constraints__)


print("Function with constraints")
usingConstraints()

print("Class with constraints")


class UsingConstraints[T: (str, int), Deferred: (sideEffect(),)]:
    print("T.__constraints__", T.__constraints__)
    print("T.__bound__", T.__bound__)
    print("Deferred.__constraints__", Deferred.__constraints__)


print("Type variable constraints using class namespace")


class TypeVarConstraintsForwardReference:
    def someGenericMethod[ValueT: (Later,)]():
        pass

    class Later:
        pass


print(
    TypeVarConstraintsForwardReference.someGenericMethod.__type_params__[
        0
    ].__constraints__
)

print("Type variable constraints are lazily evaluated")


class TypeVarConstraintsLazyEvaluation[T: Undefined, U: (Undefined,)]:
    pass


for type_param in TypeVarConstraintsLazyEvaluation.__type_params__:
    for attribute_name in ("__bound__", "__constraints__"):
        try:
            print(attribute_name, getattr(type_param, attribute_name))
        except NameError as e:
            print(attribute_name, type(e).__name__, e)

Undefined = "defined"

print("Type variable constraints after definition")
for type_param in TypeVarConstraintsLazyEvaluation.__type_params__:
    print(type_param.__bound__, type_param.__constraints__)

print("Module attribution of typing objects")

print("TypeVar:", TypeVar("T").__module__)
print("ParamSpec:", ParamSpec("P").__module__)
print("TypeVarTuple:", TypeVarTuple("Ts").__module__)
print("TypeAliasType:", TypeAliasType("Alias", int).__module__)


def makeTypeAliasType():
    return TypeAliasType("FunctionAlias", int)


print("Function alias:", makeTypeAliasType().__module__)


class TypeAliasTypeContainer:
    Alias = TypeAliasType("ClassAlias", int)


print("Class alias:", TypeAliasTypeContainer.Alias.__module__)


print("Type parameter identity in functions, aliases, and nested scopes:")


class BoxIdentity[T]:
    item: T

    def get(self) -> T:
        return T


(box_t,) = BoxIdentity.__type_params__
print(
    "class identity:",
    BoxIdentity.__annotations__["item"] is box_t,
    BoxIdentity.get.__annotations__["return"] is box_t,
    BoxIdentity().get() is box_t,
)


def funcIdentity[T](x: T) -> list[T]:
    return [x, T]


(func_t,) = funcIdentity.__type_params__
func_hints = get_type_hints(funcIdentity)
print(
    "function identity:",
    func_hints["x"] is func_t,
    func_hints["return"].__args__[0] is func_t,
    funcIdentity(1)[1] is func_t,
)


def funcDefaultParamIdentity[T](x: T = 1, *, y: T = 2) -> T:
    return T


(func_def_t,) = funcDefaultParamIdentity.__type_params__
print(
    "default-param annotation identity:",
    funcDefaultParamIdentity.__annotations__["x"] is func_def_t,
    funcDefaultParamIdentity.__annotations__["y"] is func_def_t,
    funcDefaultParamIdentity.__annotations__["return"] is func_def_t,
    funcDefaultParamIdentity() is func_def_t,
)


def genIdentity[T](x: T) -> T:
    yield T


(gen_t,) = genIdentity.__type_params__
print(
    "generator identity:",
    genIdentity.__annotations__["x"] is gen_t,
    genIdentity.__annotations__["return"] is gen_t,
    next(genIdentity(1)) is gen_t,
)


async def asyncFuncIdentity[T](x: T) -> T:
    return T


(async_t,) = asyncFuncIdentity.__type_params__
coro = asyncFuncIdentity(1)
try:
    coro.send(None)
except StopIteration as exc:
    async_ret = exc.value
print(
    "async function identity:",
    asyncFuncIdentity.__annotations__["x"] is async_t,
    asyncFuncIdentity.__annotations__["return"] is async_t,
    async_ret is async_t,
)


async def asyncGenIdentity[T](x: T) -> T:
    yield T


(asyncgen_t,) = asyncGenIdentity.__type_params__
agen = asyncGenIdentity(1)
try:
    agen.__anext__().send(None)
except StopIteration as exc:
    asyncgen_val = exc.value
print(
    "async generator identity:",
    asyncGenIdentity.__annotations__["x"] is asyncgen_t,
    asyncgen_val is asyncgen_t,
)


def outerNested[A, B]():
    def innerNested[C, D]():
        return A, B, C, D

    return innerNested


inner_nested = outerNested()
nested_a, nested_b, nested_c, nested_d = inner_nested()
print(
    "nested generic functions:",
    outerNested.__type_params__ == (nested_a, nested_b),
    inner_nested.__type_params__ == (nested_c, nested_d),
    [x.__name__ for x in inner_nested()],
)


def funcWithLambda[T]():
    return lambda: T


(func_lambda_t,) = funcWithLambda.__type_params__
print("function lambda closure:", funcWithLambda()() is func_lambda_t)


type PairIdentity[T] = tuple[T, T]
(pair_t,) = PairIdentity.__type_params__
print(
    "alias value identity:",
    PairIdentity.__value__.__args__[0] is pair_t,
    PairIdentity.__value__.__args__[1] is pair_t,
)


type AliasWithLambda[T] = lambda: T
(alias_lambda_t,) = AliasWithLambda.__type_params__
print("alias lambda identity:", AliasWithLambda.__value__() is alias_lambda_t)


type AliasWithComp[T] = [T for _ in (1,)]
(alias_comp_t,) = AliasWithComp.__type_params__
print("alias comp identity:", AliasWithComp.__value__[0] is alias_comp_t)


type AliasWithGen[T] = (T for _ in (1,))
(alias_gen_t,) = AliasWithGen.__type_params__
print("alias gen identity:", next(AliasWithGen.__value__) is alias_gen_t)


class ParentWithAlias[A]:
    type TA1[B] = dict[A, B]


(parent_a,) = ParentWithAlias.__parameters__
(parent_b,) = ParentWithAlias.TA1.__parameters__
print(
    "class nested alias identity:",
    ParentWithAlias.TA1.__value__ == dict[parent_a, parent_b],
    ParentWithAlias.TA1.__value__,
)


def outerFuncWithAlias[A]():
    type InnerAlias[B] = dict[A, B]
    return InnerAlias


inner_alias = outerFuncWithAlias()
(outer_a,) = outerFuncWithAlias.__type_params__
(inner_b,) = inner_alias.__type_params__
print(
    "function nested alias identity:", inner_alias.__value__ == dict[outer_a, inner_b]
)


def allKindsFunc[T, *Ts, **P](x: T, *args: *Ts) -> Callable[P, T]:
    return T, Ts, P


ak_t, ak_ts, ak_p = allKindsFunc.__type_params__
print(
    "function all param kinds:",
    allKindsFunc.__annotations__["x"] is ak_t,
    allKindsFunc.__annotations__["args"].__args__[0] is ak_ts,
    allKindsFunc.__annotations__["return"].__args__[0] is ak_p,
    allKindsFunc.__annotations__["return"].__args__[1] is ak_t,
    allKindsFunc(1) == (ak_t, ak_ts, ak_p),
)


type AllKindsAlias[T, *Ts, **P] = tuple[T, *Ts, Callable[P, T]]
aka_t, aka_ts, aka_p = AllKindsAlias.__type_params__
aka_args = AllKindsAlias.__value__.__args__
print(
    "alias all param kinds:",
    aka_args[0] is aka_t,
    aka_args[1].__args__[0] is aka_ts,
    aka_args[2].__args__[0] is aka_p,
    aka_args[2].__args__[1] is aka_t,
)


type RecursiveTree[T] = T | list[RecursiveTree[T]]
(tree_t,) = RecursiveTree.__type_params__
print(
    "recursive alias identity:",
    RecursiveTree.__value__.__args__[0] is tree_t,
    RecursiveTree.__value__.__args__[1].__args__[0].__args__[0] is tree_t,
)


def unusedTypeParamFunc[T]():
    return 1


type UnusedTypeParamAlias[T] = int
print(
    "unused type params:",
    len(unusedTypeParamFunc.__type_params__),
    len(UnusedTypeParamAlias.__type_params__),
    UnusedTypeParamAlias.__value__ is int,
)


def dependentBoundFunc[T, U: list[T]]():
    return T, U


db_t, db_u = dependentBoundFunc.__type_params__
print(
    "dependent bound func:",
    db_u.__bound__.__args__[0] is db_t,
    dependentBoundFunc() == (db_t, db_u),
)


type DependentBoundAlias[T, U: list[T]] = tuple[T, U]
dba_t, dba_u = DependentBoundAlias.__type_params__
print(
    "dependent bound alias:",
    dba_u.__bound__.__args__[0] is dba_t,
    DependentBoundAlias.__value__ == tuple[dba_t, dba_u],
)


try:

    def badKwDefault[UnboundKwT](*, x: UnboundKwT = UnboundKwT):
        return x

    print("unexpectedly defined badKwDefault")
except NameError as err:
    print("kw-only default NameError:", err)

try:

    async def badAsyncKwDefault[UnboundKwT](*, x: UnboundKwT = UnboundKwT):
        return x

    print("unexpectedly defined badAsyncKwDefault")
except NameError as err:
    print("async kw-only default NameError:", err)


def outerShadowDefaults():
    T = "outer_T"

    def inner[T](a: T = T, *, b: T = T) -> T:
        return a, b, T

    return inner


shadow_inner = outerShadowDefaults()
(shadow_t,) = shadow_inner.__type_params__
sa, sb, st = shadow_inner()
print(
    "shadowed defaults:",
    sa == "outer_T",
    sb == "outer_T",
    st is shadow_t,
    shadow_inner.__annotations__["a"] is shadow_t,
    shadow_inner.__annotations__["b"] is shadow_t,
)


class ShadowClassDefaults[T]:
    def method[T](self, x: T = T, *, y: T = T) -> T:
        return x, y, T


(sc_t,) = ShadowClassDefaults.__type_params__
(sm_t,) = ShadowClassDefaults.method.__type_params__
scx, scy, sct = ShadowClassDefaults().method()
print(
    "shadow class/method defaults:",
    sc_t is not sm_t,
    scx is sc_t,
    scy is sc_t,
    sct is sm_t,
    ShadowClassDefaults.method.__annotations__["x"] is sm_t,
    ShadowClassDefaults.method.__annotations__["y"] is sm_t,
)


loop_funcs = []
loop_aliases = []
for _ in range(2):

    def loopFunc[T](x: T) -> T:
        return T

    type LoopAlias[T] = list[T]
    loop_funcs.append(loopFunc)
    loop_aliases.append(LoopAlias)

print(
    "loop definitions:",
    loop_funcs[0].__type_params__[0] is not loop_funcs[1].__type_params__[0],
    loop_funcs[0](1) is loop_funcs[0].__type_params__[0],
    loop_funcs[1](1) is loop_funcs[1].__type_params__[0],
    loop_funcs[0].__annotations__["x"] is loop_funcs[0].__type_params__[0],
    loop_funcs[1].__annotations__["x"] is loop_funcs[1].__type_params__[0],
    loop_aliases[0].__type_params__[0] is not loop_aliases[1].__type_params__[0],
    loop_aliases[0].__value__.__args__[0] is loop_aliases[0].__type_params__[0],
    loop_aliases[1].__value__.__args__[0] is loop_aliases[1].__type_params__[0],
)


class PrivateTypeParamContainer:
    def method[__T](self, x: __T) -> __T:
        return __T

    type Alias[__T] = list[__T]


(priv_m_t,) = PrivateTypeParamContainer.method.__type_params__
(priv_a_t,) = PrivateTypeParamContainer.Alias.__type_params__
print(
    "private type param names:",
    priv_m_t.__name__,
    PrivateTypeParamContainer.method.__annotations__["x"] is priv_m_t,
    PrivateTypeParamContainer().method(1) is priv_m_t,
    priv_a_t.__name__,
    PrivateTypeParamContainer.Alias.__value__.__args__[0] is priv_a_t,
)


class ClassBodyReadsTypeParams[T]:
    seen = __type_params__
    annot: __type_params__


print(
    "class body reads __type_params__:",
    ClassBodyReadsTypeParams.seen == ClassBodyReadsTypeParams.__type_params__,
    ClassBodyReadsTypeParams.seen[0] is ClassBodyReadsTypeParams.__type_params__[0],
    ClassBodyReadsTypeParams.__annotations__["annot"]
    == ClassBodyReadsTypeParams.__type_params__,
)


class ClassBodyOverridesTypeParams[T]:
    orig = __type_params__
    __type_params__ = (1,)


print(
    "class body overrides __type_params__:",
    ClassBodyOverridesTypeParams.__type_params__,
    ClassBodyOverridesTypeParams.orig == ClassBodyOverridesTypeParams.__parameters__,
    ClassBodyOverridesTypeParams.__orig_bases__,
)


class ClassBodyDeletesTypeParams[T]:
    orig = __type_params__
    del __type_params__


print(
    "class body deletes __type_params__:",
    ClassBodyDeletesTypeParams.__type_params__,
    "__type_params__" in ClassBodyDeletesTypeParams.__dict__,
    ClassBodyDeletesTypeParams.orig == ClassBodyDeletesTypeParams.__parameters__,
)


def classBodyDeletesTypeParamsInFunction():
    __type_params__ = "outer"

    class Inner[T]:
        seen = __type_params__
        del __type_params__
        try:
            after_del = __type_params__
        except NameError:
            after_del = "NameError"

    return Inner


inner_del_tp = classBodyDeletesTypeParamsInFunction()
print(
    "class body deletes __type_params__ in function:",
    inner_del_tp.seen == inner_del_tp.__parameters__,
    inner_del_tp.after_del,
)


type NonGenericAlias = int
print(
    "non-generic alias metadata:",
    NonGenericAlias.__name__,
    NonGenericAlias.__type_params__,
    NonGenericAlias.__parameters__,
    NonGenericAlias.__value__,
    NonGenericAlias | str,
)
try:
    _ = NonGenericAlias[int]
    print("unexpectedly subscripted NonGenericAlias")
except TypeError as err:
    print("non-generic alias subscript TypeError:", err)


class KwCaptureBase:
    def __init_subclass__(cls, **kwargs):
        cls.saved_kw = kwargs


class GenericClassKwDirect[T](KwCaptureBase, kw=T):
    pass


class GenericClassKwUnpack[T](KwCaptureBase, **{"kw": T}):
    pass


def makeMetaForTypeParam(tp):
    class CustomMeta(type):
        saved_tp = tp

    return CustomMeta


class GenericClassMetaWithTypeParam[T](metaclass=makeMetaForTypeParam(T)):
    pass


class GenericClassKwLambda[T](KwCaptureBase, kw=lambda: T):
    pass


print(
    "generic class keywords:",
    GenericClassKwDirect.saved_kw["kw"] is GenericClassKwDirect.__type_params__[0],
    GenericClassKwUnpack.saved_kw["kw"] is GenericClassKwUnpack.__type_params__[0],
    type(GenericClassMetaWithTypeParam).saved_tp
    is GenericClassMetaWithTypeParam.__type_params__[0],
    GenericClassKwLambda.saved_kw["kw"]() is GenericClassKwLambda.__type_params__[0],
)


class OuterClassWithGenericNested:
    class NestedMeta(type):
        pass

    NestedBase = KwCaptureBase
    NestedKwVal = 42
    NestedKwDict = {"from_dict": 99}

    class Inner[T](
        NestedBase, metaclass=NestedMeta, a=NestedKwVal, b=T, **NestedKwDict
    ):
        pass


print(
    "nested generic class in class:",
    type(OuterClassWithGenericNested.Inner) is OuterClassWithGenericNested.NestedMeta,
    OuterClassWithGenericNested.Inner.saved_kw["a"] == 42,
    OuterClassWithGenericNested.Inner.saved_kw["b"]
    is OuterClassWithGenericNested.Inner.__type_params__[0],
    OuterClassWithGenericNested.Inner.saved_kw["from_dict"] == 99,
)


class OuterClassShadowingTypeParam:
    T = "outer_class_T"

    class Inner[T](KwCaptureBase, kw=T):
        body_t = T


print(
    "outer class shadows nested generic class kw:",
    OuterClassShadowingTypeParam.Inner.saved_kw["kw"],
    OuterClassShadowingTypeParam.Inner.body_t
    is OuterClassShadowingTypeParam.Inner.__type_params__[0],
)


class OuterClassDelTypeParam:
    T = "outer_T"
    del T

    class Inner[T](KwCaptureBase, kw=T):
        pass


print(
    "outer class deleted T falls back to inner T:",
    OuterClassDelTypeParam.Inner.saved_kw["kw"]
    is OuterClassDelTypeParam.Inner.__type_params__[0],
)


GlobalFallbackX = "global_X"


def outerClassKeywordFallbacks():
    GlobalFallbackX = "closure_X"
    ClosureY = "closure_Y"

    class Outer:
        class InnerBefore[T](KwCaptureBase, x=GlobalFallbackX, y=ClosureY, t=T):
            pass

        GlobalFallbackX = "class_X"
        del GlobalFallbackX

        class InnerAfterDel[T](KwCaptureBase, x=GlobalFallbackX, y=ClosureY, t=T):
            pass

    return Outer.InnerBefore, Outer.InnerAfterDel


inner_before, inner_after_del = outerClassKeywordFallbacks()
print(
    "outer class keyword fallbacks:",
    inner_before.saved_kw["x"],
    inner_before.saved_kw["y"],
    inner_before.saved_kw["t"] is inner_before.__type_params__[0],
    inner_after_del.saved_kw["x"],
    inner_after_del.saved_kw["y"],
    inner_after_del.saved_kw["t"] is inner_after_del.__type_params__[0],
)


class OuterGenericClass[A]:
    class InnerGenericClass[B](KwCaptureBase, a=A, b=B):
        pass


print(
    "nested generic classes keywords:",
    OuterGenericClass.InnerGenericClass.saved_kw["a"]
    is OuterGenericClass.__type_params__[0],
    OuterGenericClass.InnerGenericClass.saved_kw["b"]
    is OuterGenericClass.InnerGenericClass.__type_params__[0],
)


def defineGlobalGenerics():
    global globalGenFunc, globalGenAsyncFunc, globalGenGenerator, globalGenAsyncGen, GlobalGenClass

    def globalGenFunc[T]():
        def inner():
            return T

        return inner

    async def globalGenAsyncFunc[T]():
        return T

    def globalGenGenerator[T]():
        yield T

    async def globalGenAsyncGen[T]():
        yield T

    class GlobalGenClass[T]:
        def method(self):
            return T

        def genericMethod[U](self):
            return T, U


defineGlobalGenerics()
coro_global = globalGenAsyncFunc()
coro_global_qn = coro_global.__qualname__
coro_global.close()
gen_global = globalGenGenerator()
gen_global_qn = gen_global.__qualname__
gen_global.close()
agen_global = globalGenAsyncGen()
print(
    "global generic qualnames:",
    globalGenFunc.__qualname__,
    globalGenFunc().__qualname__,
    globalGenAsyncFunc.__qualname__,
    coro_global_qn,
    globalGenGenerator.__qualname__,
    gen_global_qn,
    globalGenAsyncGen.__qualname__,
    agen_global.__qualname__,
    GlobalGenClass.__qualname__,
    GlobalGenClass.method.__qualname__,
    GlobalGenClass.genericMethod.__qualname__,
)


class GlobalGenericsInClass:
    global globalGenFuncInClass, GlobalGenClassInClass

    def globalGenFuncInClass[T]():
        return T

    class GlobalGenClassInClass[T]:
        pass


print(
    "global generic qualnames in class:",
    globalGenFuncInClass.__qualname__,
    GlobalGenClassInClass.__qualname__,
)


def constTuplePair[T: (1, 2)]():
    return T


def constTupleSingle[T: (1,)]():
    return T


def constTupleEmpty[T: ()]():
    return T


def constTupleStrs[T: ("int", "str")]():
    return T


def constTupleNested[T: ((1, 2), (3, 4))]():
    return T


def constTupleUnary[T: (-1, 2)]():
    return T


def constTupleBinOp[T: (1 + 2, 3)]():
    return T


def constTupleUnaryOps[T: (~1, +2, -3, not 1)]():
    return T


def constTupleStrAdd[T: ("a" + "b", "c")]():
    return T


def constTupleSubscript[T: ((1, 2)[0], 3)]():
    return T


def constTupleNestedUnary[T: (1, (2, -3))]():
    return T


def constTupleSlice[T: ((1, 2, 3)[0:2], 4)]():
    return T


def constTupleOversize[T: ("a" * 5000, 1)]():
    return T


def constTupleDivZero[T: (1 / 0, 2)]():
    return T


def mixedTupleConstraint[T: (1, int)]():
    return T


class ConstTupleClass[T: (1, 2)]:
    pass


type ConstTupleAlias[T: (1, 2)] = T

for label, obj in (
    ("pair", constTuplePair),
    ("single", constTupleSingle),
    ("empty", constTupleEmpty),
    ("strs", constTupleStrs),
    ("nested", constTupleNested),
    ("unary", constTupleUnary),
    ("binop", constTupleBinOp),
    ("unary_ops", constTupleUnaryOps),
    ("str_add", constTupleStrAdd),
    ("subscript", constTupleSubscript),
    ("nested_unary", constTupleNestedUnary),
    ("slice", constTupleSlice),
    ("mixed", mixedTupleConstraint),
    ("class", ConstTupleClass),
    ("alias", ConstTupleAlias),
):
    tp = obj.__type_params__[0]
    print("const tuple typevar:", label, repr(tp.__bound__), repr(tp.__constraints__))

tp_oversize = constTupleOversize.__type_params__[0]
print(
    "const tuple typevar oversize:",
    tp_oversize.__bound__ is None,
    len(tp_oversize.__constraints__),
    len(tp_oversize.__constraints__[0]) if tp_oversize.__constraints__ else None,
)

tp_divzero = constTupleDivZero.__type_params__[0]
try:
    _ = tp_divzero.__bound__
    dz_bound = "none"
except Exception as exc:
    dz_bound = (type(exc).__name__, str(exc))
try:
    _ = tp_divzero.__constraints__
    dz_constraints = "none"
except Exception as exc:
    dz_constraints = (type(exc).__name__, str(exc))
print("const tuple typevar divzero:", dz_bound, dz_constraints)


# CPython 3.12.0 through 3.12.3 mangle private names in PEP 695 class
# headers, see gh-119311, fixed in 3.12.4. Nuitka follows that for those
# versions, so the individual cases below report their exception there.
__X = "global___X"
__A = "global___A"
__loc = "global___loc"


class GlobalPrivMeta(type):
    meta_tag = "global_priv_meta"


class OuterPrivMeta(type):
    meta_tag = "outer_priv_meta"


__Meta = GlobalPrivMeta


class PrivAttrObj:
    _PrivGenericTop__T = "Top_T_attr"
    _Inner__T = "Inner_T_attr"
    _OuterPrivMangle__attr = "Outer_attr"


setattr(PrivAttrObj, "__attr", "plain_attr")
setattr(PrivAttrObj, "__T", "plain_T_attr")


try:

    class PrivGenericTop[__T, __U: list[__T], *__Ts, **__P](
        list[__T],
        KwCaptureBase,
        kw=__T,
        ts=__Ts,
        p=__P,
        ta=PrivAttrObj.__T,
        a=PrivAttrObj.__attr,
        lam=lambda: (__T, PrivAttrObj.__T, PrivAttrObj.__attr),
        lam_args=lambda __T, __a: (__T, __a),
    ):
        x: __T
        y = __T

        def method(self, __a: __T) -> tuple[__T, __U, __Ts, __P]:
            return (__T, __U, __Ts, __P, __a)

        type InnerAlias[__V] = tuple[__T, __V]

    pt_t, pt_u, pt_ts, pt_p = PrivGenericTop.__type_params__
    print(
        "private generic class top:",
        (pt_t.__name__, pt_u.__name__, pt_ts.__name__, pt_p.__name__),
        pt_u.__bound__.__args__[0] is pt_t,
        PrivGenericTop.__orig_bases__[0].__args__[0] is pt_t,
        PrivGenericTop.saved_kw["kw"] is pt_t,
        PrivGenericTop.saved_kw["ts"] is pt_ts,
        PrivGenericTop.saved_kw["p"] is pt_p,
        PrivGenericTop.saved_kw["ta"],
        PrivGenericTop.saved_kw["a"],
        PrivGenericTop.saved_kw["lam"]() == (pt_t, "Top_T_attr", "plain_attr"),
        PrivGenericTop.saved_kw["lam_args"].__code__.co_varnames,
        PrivGenericTop.saved_kw["lam_args"](1, 2),
        PrivGenericTop.__annotations__["x"] is pt_t,
        PrivGenericTop.y is pt_t,
        PrivGenericTop().method(7) == (pt_t, pt_u, pt_ts, pt_p, 7),
        PrivGenericTop.InnerAlias.__value__.__args__[0] is pt_t,
        PrivGenericTop.InnerAlias.__value__.__args__[1]
        is PrivGenericTop.InnerAlias.__type_params__[0],
    )
except Exception as exc:
    print(
        "private generic class top:",
        type(exc).__name__,
        str(exc),
    )


try:

    class _LeadPrivGeneric[__T](list[__T]):
        x: __T
        y = __T

    class ___[__T](list[__T]):
        x: __T
        y = __T

    class DunderParamGeneric[__T__](list[__T__]):
        x: __T__
        y = __T__

    print(
        "private generic class underscore edge cases:",
        _LeadPrivGeneric.__orig_bases__[0].__args__[0]
        is _LeadPrivGeneric.__type_params__[0],
        _LeadPrivGeneric.y is _LeadPrivGeneric.__type_params__[0],
        _LeadPrivGeneric.__annotations__["x"] is _LeadPrivGeneric.__type_params__[0],
        ___.__orig_bases__[0].__args__[0] is ___.__type_params__[0],
        ___.y is ___.__type_params__[0],
        ___.__annotations__["x"] is ___.__type_params__[0],
        DunderParamGeneric.__orig_bases__[0].__args__[0]
        is DunderParamGeneric.__type_params__[0],
        DunderParamGeneric.y is DunderParamGeneric.__type_params__[0],
        DunderParamGeneric.__annotations__["x"]
        is DunderParamGeneric.__type_params__[0],
    )
except Exception as exc:
    print(
        "private generic class underscore edge cases:",
        type(exc).__name__,
        str(exc),
    )


try:

    class OuterPrivMangle:
        __X = "outer_priv_X"
        __Meta = OuterPrivMeta

        def __dec(cls):
            cls.decorated_by = "outer_priv_dec"
            return cls

        @__dec
        class __Inner[__T: __X](
            list[__T],
            KwCaptureBase,
            metaclass=__Meta,
            kw=__T,
            x=__X,
            a=PrivAttrObj.__attr,
            ta=PrivAttrObj.__T,
        ):
            x_ann: __T
            y = __T

            def get_t(self):
                return __T

        class InnerPublicParam[T](KwCaptureBase, x=__X, a=PrivAttrObj.__attr):
            pass

        class ___[__T](
            list[__T],
            KwCaptureBase,
            x=__X,
            a=PrivAttrObj.__attr,
            t=__T,
            ta=PrivAttrObj.__T,
        ):
            y = __T

    outer_inner = OuterPrivMangle._OuterPrivMangle__Inner
    (oi_t,) = outer_inner.__type_params__
    print(
        "nested private generic class in outer class:",
        outer_inner.__name__,
        outer_inner.decorated_by,
        type(outer_inner).meta_tag,
        oi_t.__bound__,
        outer_inner.__orig_bases__[0].__args__[0] is oi_t,
        outer_inner.saved_kw["kw"] is oi_t,
        outer_inner.saved_kw["x"],
        outer_inner.saved_kw["a"],
        outer_inner.saved_kw["ta"],
        outer_inner.__annotations__["x_ann"] is oi_t,
        outer_inner.y is oi_t,
        outer_inner().get_t() is oi_t,
        OuterPrivMangle.InnerPublicParam.saved_kw,
        OuterPrivMangle.___.saved_kw["x"],
        OuterPrivMangle.___.saved_kw["a"],
        OuterPrivMangle.___.saved_kw["t"] is OuterPrivMangle.___.__type_params__[0],
        OuterPrivMangle.___.saved_kw["ta"],
        OuterPrivMangle.___.y is OuterPrivMangle.___.__type_params__[0],
    )
except Exception as exc:
    print(
        "nested private generic class in outer class:",
        type(exc).__name__,
        str(exc),
    )


try:

    class OuterPrivGen[__A]:
        class InnerPrivGen[__B](KwCaptureBase, a=__A, b=__B):
            pass

        class InnerNonGen(KwCaptureBase, a=__A):
            pass

        class InnerSameName[__A](list[__A]):
            y = __A

    print(
        "nested generic classes with private params:",
        OuterPrivGen.InnerPrivGen.saved_kw["a"],
        OuterPrivGen.InnerPrivGen.saved_kw["b"]
        is OuterPrivGen.InnerPrivGen.__type_params__[0],
        OuterPrivGen.InnerNonGen.saved_kw["a"] is OuterPrivGen.__type_params__[0],
        OuterPrivGen.InnerSameName.__orig_bases__[0].__args__[0]
        is OuterPrivGen.InnerSameName.__type_params__[0],
        OuterPrivGen.InnerSameName.y is OuterPrivGen.InnerSameName.__type_params__[0],
        OuterPrivGen.InnerSameName.__type_params__[0]
        is not OuterPrivGen.__type_params__[0],
    )
except Exception as exc:
    print(
        "nested generic classes with private params:",
        type(exc).__name__,
        str(exc),
    )


try:

    class OuterMethodPrivGen:
        def make(self):
            __loc = "method_loc"

            class Inner[__T](
                KwCaptureBase,
                loc=__loc,
                t=__T,
                comp=[__loc for _ in (1,)],
                comp_t=[__T for _ in (1,)],
            ):
                y = __T

            return Inner

    method_inner = OuterMethodPrivGen().make()
    (mi_t,) = method_inner.__type_params__
    print(
        "generic class inside method private mangling:",
        method_inner.saved_kw["loc"],
        method_inner.saved_kw["t"] is mi_t,
        method_inner.saved_kw["comp"],
        method_inner.saved_kw["comp_t"] == [mi_t],
        method_inner.y is mi_t,
    )
except Exception as exc:
    print(
        "generic class inside method private mangling:",
        type(exc).__name__,
        str(exc),
    )


try:

    class OuterPrivNoGlobal:
        __OnlyOuter = "only_outer"

        class InnerNonGen(KwCaptureBase, x=__OnlyOuter):
            pass

        try:

            class InnerGenKw[T](KwCaptureBase, x=__OnlyOuter):
                pass

        except NameError as exc:
            gen_kw_err = str(exc)

        class InnerGenBound[T: __OnlyOuter]:
            pass

    try:
        _unused_bound = OuterPrivNoGlobal.InnerGenBound.__type_params__[0].__bound__
    except NameError as exc:
        outer_priv_bound_err = str(exc)

    class OuterPrivGenNoGlobal[__OnlyA]:
        try:

            class InnerPrivGen[__B](KwCaptureBase, a=__OnlyA):
                pass

        except NameError as exc:
            inner_err = str(exc)

    print(
        "generic class private no-global NameErrors:",
        OuterPrivNoGlobal.InnerNonGen.saved_kw["x"],
        OuterPrivNoGlobal.gen_kw_err,
        outer_priv_bound_err,
        OuterPrivGenNoGlobal.inner_err,
    )
except Exception as exc:
    print(
        "generic class private no-global NameErrors:",
        type(exc).__name__,
        str(exc),
    )


try:

    class OuterPrivMethodAndAlias:
        __OnlyAttr = "class_only_attr"
        PubAttr = "class_pub_attr"

        def method[__T: __OnlyAttr](self, a: __T, b: __OnlyAttr, c: PubAttr):
            return (__T, a, b, c)

        async def async_method[__T: __OnlyAttr](self, a: __T, b: __OnlyAttr):
            return (__T, a, b)

        type Alias[__T: __OnlyAttr] = tuple[__T, __OnlyAttr]

    (opma_m_t,) = OuterPrivMethodAndAlias.method.__type_params__
    (opma_am_t,) = OuterPrivMethodAndAlias.async_method.__type_params__
    (opma_a_t,) = OuterPrivMethodAndAlias.Alias.__type_params__
    print(
        "generic method and alias private class attrs:",
        opma_m_t.__bound__,
        OuterPrivMethodAndAlias.method.__annotations__["a"] is opma_m_t,
        OuterPrivMethodAndAlias.method.__annotations__["b"],
        OuterPrivMethodAndAlias.method.__annotations__["c"],
        OuterPrivMethodAndAlias().method(1, 2, 3) == (opma_m_t, 1, 2, 3),
        opma_am_t.__bound__,
        OuterPrivMethodAndAlias.async_method.__annotations__["a"] is opma_am_t,
        OuterPrivMethodAndAlias.async_method.__annotations__["b"],
        opma_a_t.__bound__,
        OuterPrivMethodAndAlias.Alias.__value__ == tuple[opma_a_t, "class_only_attr"],
    )
except Exception as exc:
    print(
        "generic method and alias private class attrs:",
        type(exc).__name__,
        str(exc),
    )


try:

    def makeClonedPrivGeneric(flag):
        res = None
        try:
            if flag:
                return res
        finally:

            class ClonedPrivGen[__T](list[__T], KwCaptureBase, kw=__T):
                y = __T

            res = ClonedPrivGen

        return res

    cloned_priv_cls = makeClonedPrivGeneric(False)
    (cpg_t,) = cloned_priv_cls.__type_params__
    print(
        "cloned private generic class in finally:",
        cloned_priv_cls.__orig_bases__[0].__args__[0] is cpg_t,
        cloned_priv_cls.saved_kw["kw"] is cpg_t,
        cloned_priv_cls.y is cpg_t,
    )
except Exception as exc:
    print(
        "cloned private generic class in finally:",
        type(exc).__name__,
        str(exc),
    )


class SuperPep695Base:
    def hello(self):
        return "SuperPep695Base.hello"


class SuperPep695Child(SuperPep695Base):
    def run(self):
        results = []

        try:

            class InnerKw[T](KwCaptureBase, s=super()):
                pass

            results.append(("class_kw", InnerKw.saved_kw))
        except Exception as exc:
            results.append(("class_kw", type(exc).__name__, str(exc)))

        try:

            class InnerKwComp[T](KwCaptureBase, s=[super() for _ in (1,)]):
                pass

            results.append(("class_kw_comp", InnerKwComp.saved_kw))
        except Exception as exc:
            results.append(("class_kw_comp", type(exc).__name__, str(exc)))

        class InnerKwLambda[T](KwCaptureBase, f=lambda x: super()):
            pass

        results.append(("class_kw_lambda", InnerKwLambda.saved_kw["f"](self).hello()))

        def inner_default[T](x=super(), *, y=super(), z=[c for c in super().hello()]):
            return (x.hello(), y.hello(), len(z))

        results.append(("func_default", inner_default()))

        def make_dec(msg):
            def dec(cls):
                cls.dec_msg = msg
                return cls

            return dec

        @make_dec(super().hello())
        class InnerDec[T]:
            pass

        results.append(
            ("class_dec_super", InnerDec.dec_msg, InnerDec.__type_params__[0].__name__)
        )

        if sys.version_info < (3, 14):
            try:

                def inner_bound[T: super()](x: T):
                    return x

                results.append(("func_bound", inner_bound.__type_params__[0].__bound__))
            except Exception as exc:
                results.append(("func_bound", type(exc).__name__, str(exc)))

            try:

                class InnerBound[T: super()]:
                    pass

                results.append(("class_bound", InnerBound.__type_params__[0].__bound__))
            except Exception as exc:
                results.append(("class_bound", type(exc).__name__, str(exc)))

            try:

                def inner_ann[T](x: super()):
                    return x

                results.append(("func_ann", inner_ann.__annotations__))
            except Exception as exc:
                results.append(("func_ann", type(exc).__name__, str(exc)))

            try:
                type LocalAlias[T: super()] = T
                results.append(("alias_bound", LocalAlias.__type_params__[0].__bound__))
            except Exception as exc:
                results.append(("alias_bound", type(exc).__name__, str(exc)))

            try:
                type LocalAliasVal = super()
                results.append(("alias_val", LocalAliasVal.__value__))
            except Exception as exc:
                results.append(("alias_val", type(exc).__name__, str(exc)))
        else:

            def inner_nongen_ann(x: super()):
                return x

            def inner_gen_ann[T](x: super()):
                return x

            def inner_bound[T: super()](x: T):
                return x

            class InnerBound[T: super()]:
                pass

            type LocalAlias[T: super()] = T
            type LocalAliasVal = super()

            for label, getter in (
                ("nongen_ann_314", lambda: inner_nongen_ann.__annotations__),
                ("gen_ann_314", lambda: inner_gen_ann.__annotations__),
                ("func_bound_314", lambda: inner_bound.__type_params__[0].__bound__),
                ("class_bound_314", lambda: InnerBound.__type_params__[0].__bound__),
                ("alias_bound_314", lambda: LocalAlias.__type_params__[0].__bound__),
                ("alias_val_314", lambda: LocalAliasVal.__value__),
            ):
                try:
                    results.append((label, getter()))
                except Exception as exc:
                    results.append((label, type(exc).__name__, str(exc)))

        return results


print("super in PEP 695 scopes:", SuperPep695Child().run())


ShadowT = "global_ShadowT"
ShadowX = "global_ShadowX"
ShadowGlob = "global_ShadowGlob"


class ClassAttrShadowTypeParams:
    ShadowT = int

    def m[ShadowT](self, x: ShadowT) -> ShadowT:
        return ShadowT

    type A[ShadowT] = list[ShadowT]

    def m2[ShadowT, U: list[ShadowT]](self):
        return ShadowT, U

    type A2[ShadowT, U: list[ShadowT]] = tuple[ShadowT, U]


print(
    "class attr shadows type params:",
    ClassAttrShadowTypeParams.m.__annotations__,
    ClassAttrShadowTypeParams().m(1) is ClassAttrShadowTypeParams.m.__type_params__[0],
    ClassAttrShadowTypeParams.A.__value__,
    ClassAttrShadowTypeParams.m2.__type_params__[1].__bound__,
    ClassAttrShadowTypeParams.A2.__type_params__[1].__bound__,
    ClassAttrShadowTypeParams.A2.__value__,
)


class ClassAttrShadowDeleted:
    ShadowT = int

    def m[ShadowT](self, x: ShadowT):
        return ShadowT

    type A[ShadowT] = list[ShadowT]

    def m2[ShadowT, U: list[ShadowT]](self):
        return ShadowT, U


del ClassAttrShadowDeleted.ShadowT
print(
    "class attr shadow after del:",
    ClassAttrShadowDeleted.m.__annotations__["x"],
    ClassAttrShadowDeleted.A.__value__,
    ClassAttrShadowDeleted.m2.__type_params__[1].__bound__,
)


class ClassAttrShadowDelInBody:
    ShadowT = int
    del ShadowT

    def m[ShadowT](self, x: ShadowT):
        return ShadowT

    type A[ShadowT] = list[ShadowT]


print(
    "class attr shadow del in body:",
    ClassAttrShadowDelInBody.m.__annotations__["x"],
    ClassAttrShadowDelInBody.A.__value__,
)


class ClassAttrDefinedAfter:
    def m[ShadowT](self, x: ShadowT):
        return ShadowT

    type A[ShadowT] = list[ShadowT]
    ShadowT = int


print(
    "class attr defined after:",
    ClassAttrDefinedAfter.m.__annotations__["x"],
    ClassAttrDefinedAfter.A.__value__,
)


class GenericClassAttrShadow[ShadowT]:
    ShadowT = int
    x: ShadowT
    type A = list[ShadowT]

    def m(self, a: ShadowT):
        return ShadowT

    def gm[U: list[ShadowT]](self):
        return ShadowT


print(
    "generic class attr shadow:",
    GenericClassAttrShadow.__annotations__,
    GenericClassAttrShadow.A.__value__,
    GenericClassAttrShadow.m.__annotations__,
    GenericClassAttrShadow().m(1) is GenericClassAttrShadow.__type_params__[0],
    GenericClassAttrShadow.gm.__type_params__[0].__bound__,
)


class DynamicClassAttrShadow[ShadowT]:
    x: ShadowT
    type A = list[ShadowT]

    def m(self, a: ShadowT):
        return ShadowT


DynamicClassAttrShadow.ShadowT = float


class DynamicMethodAndAliasShadow:
    def m[ShadowT](self, x: ShadowT):
        return ShadowT

    type A[ShadowT] = list[ShadowT]


DynamicMethodAndAliasShadow.ShadowT = float
print(
    "dynamic class attr shadow:",
    DynamicClassAttrShadow.__annotations__,
    DynamicClassAttrShadow.A.__value__,
    DynamicClassAttrShadow.m.__annotations__,
    DynamicMethodAndAliasShadow.m.__annotations__,
    DynamicMethodAndAliasShadow.A.__value__,
)


def outerClosureShadowing():
    ShadowX = "closure_ShadowX"

    class BoundShadow:
        ShadowX = "class_ShadowX"
        x: ShadowX
        type A = ShadowX

        def m[U: ShadowX](self, a: ShadowX):
            return ShadowX

    class BoundDelShadow:
        ShadowX = "class_ShadowX"
        x: ShadowX
        type A = ShadowX

        def m[U: ShadowX](self, a: ShadowX):
            return ShadowX

    del BoundDelShadow.ShadowX

    class DynClosureShadow:
        x: ShadowX
        type A = ShadowX

        def m(self, a: ShadowX):
            return ShadowX

    DynClosureShadow.ShadowX = "dyn_ShadowX"

    if False:
        UnboundClosureX = 1

    class UnboundFallbackShadow:
        type A = UnboundClosureX
        type B = UnboundClosureX

    UnboundFallbackShadow.UnboundClosureX = 42
    v_present = UnboundFallbackShadow.A.__value__
    del UnboundFallbackShadow.UnboundClosureX
    try:
        v_missing = UnboundFallbackShadow.B.__value__
    except NameError as exc:
        v_missing = ("NameError", str(exc))

    return BoundShadow, BoundDelShadow, DynClosureShadow, v_present, v_missing


bs, bds, dcs, u_present, u_missing = outerClosureShadowing()
print(
    "outer closure shadowing:",
    bs.__annotations__,
    bs.A.__value__,
    bs.m.__type_params__[0].__bound__,
    bs.m.__annotations__,
    bs().m(1),
    bds.__annotations__,
    bds.A.__value__,
    bds.m.__type_params__[0].__bound__,
    bds.m.__annotations__,
    bds().m(1),
    dcs.__annotations__,
    dcs.A.__value__,
    dcs.m.__annotations__,
    u_present,
    u_missing,
)


def globalAndNonlocalInClassDeferred():
    ShadowGlob = "closure_ShadowGlob"
    ShadowNL = "closure_ShadowNL"

    class WithGlobal:
        global ShadowGlob
        type A = ShadowGlob
        type B[ShadowGlob] = ShadowGlob

    WithGlobal.ShadowGlob = "dyn_WithGlobal"

    class WithNonlocal:
        nonlocal ShadowNL
        type A = ShadowNL
        type B[ShadowNL] = ShadowNL

    val_nl_before = (
        WithNonlocal.A.__value__,
        WithNonlocal.B.__value__ is WithNonlocal.B.__type_params__[0],
    )

    class WithNonlocalDyn:
        nonlocal ShadowNL
        type A = ShadowNL
        type B[ShadowNL] = ShadowNL

    WithNonlocalDyn.ShadowNL = "dyn_WithNonlocal"

    return (
        WithGlobal.A.__value__,
        WithGlobal.B.__value__,
        val_nl_before,
        WithNonlocalDyn.A.__value__,
        WithNonlocalDyn.B.__value__,
    )


print("global/nonlocal in class deferred:", globalAndNonlocalInClassDeferred())


__class__ = "global___class__"


class DeferredDunderClassImplicit:
    type A = __class__
    x: __class__


class DeferredDunderClassBound:
    __class__ = 123
    type A = __class__
    x: __class__


class DeferredDunderClassDeleted:
    __class__ = 123
    del __class__
    type A = __class__
    x: __class__


print(
    "deferred __class__ shadowing:",
    DeferredDunderClassImplicit.A.__value__ is DeferredDunderClassImplicit,
    DeferredDunderClassImplicit.__annotations__,
    DeferredDunderClassBound.A.__value__,
    DeferredDunderClassBound.__annotations__,
    DeferredDunderClassDeleted.A.__value__,
    DeferredDunderClassDeleted.__annotations__,
)


class OuterShadowNestedBound:
    ShadowT = int

    class InnerSelf[ShadowT: ShadowT]:
        pass

    class InnerOther[ShadowT, U: ShadowT]:
        pass


class OuterDynNestedBound:
    class Inner[ShadowT, U: list[ShadowT]]:
        pass


OuterDynNestedBound.ShadowT = float
print(
    "outer class shadows nested TypeVar bound:",
    OuterShadowNestedBound.InnerSelf.__type_params__[0].__bound__,
    OuterShadowNestedBound.InnerOther.__type_params__[1].__bound__,
    OuterDynNestedBound.Inner.__type_params__[1].__bound__,
)


class PrivClassAttrShadow:
    __T = int
    type A[__T] = list[__T]

    def m[__T](self, x: __T):
        return __T


print(
    "private class attr shadows private type param:",
    PrivClassAttrShadow.A.__value__,
    PrivClassAttrShadow.m.__annotations__,
    PrivClassAttrShadow().m(1) is PrivClassAttrShadow.m.__type_params__[0],
)


def testClassDecoratorOrderAndScope():
    events = []

    def makeDec(name):
        events.append("dec_expr:" + name)

        def dec(cls):
            events.append("dec_apply:" + name)
            cls.decs = getattr(cls, "decs", []) + [name]
            return cls

        return dec

    class OrderMeta(type):
        @classmethod
        def __prepare__(mcls, name, bases, **kw):
            events.append("prepare:" + name)
            return {}

        def __new__(mcls, name, bases, ns, **kw):
            events.append("new:" + name)
            return super().__new__(mcls, name, bases, ns)

    class DummyOrderBase:
        pass

    def getBase(label):
        events.append("base:" + label)
        return DummyOrderBase

    def getMeta(label):
        events.append("meta:" + label)
        return OrderMeta

    def getKw(label):
        events.append("kw:" + label)
        return label

    @makeDec("g1")
    @makeDec("g2")
    class DecOrderGen[T](getBase("g"), metaclass=getMeta("g"), k=getKw("g")):
        events.append("body:g")
        tp = T

    events_gen = list(events)
    events.clear()

    @makeDec("p1")
    @makeDec("p2")
    class DecOrderPlain(getBase("p"), metaclass=getMeta("p"), k=getKw("p")):
        events.append("body:p")

    events_plain = list(events)

    T = "outer_dec_T"

    def captureDec(val):
        def dec(cls):
            cls.captured = val
            return cls

        return dec

    @captureDec(T)
    class DecOuterScope[T]:
        body_t = T

    class SimpleAwaitable:
        def __init__(self, value):
            self.value = value

        def __await__(self):
            if False:
                yield None
            return self.value

    async def asyncDecGen():
        @(await SimpleAwaitable(captureDec("awaited_dec")))
        class AsyncDecCls[T]:
            body_t = T

        return AsyncDecCls

    coro = asyncDecGen()
    try:
        coro.send(None)
    except StopIteration as stop:
        async_cls = stop.value

    def genDecGen():
        @(yield "need_dec")
        class YieldDecCls[T]:
            body_t = T

        return YieldDecCls

    gen = genDecGen()
    yielded = next(gen)
    try:
        gen.send(captureDec("yielded_dec"))
    except StopIteration as stop:
        yield_cls = stop.value

    return (
        events_gen,
        DecOrderGen.decs,
        DecOrderGen.tp is DecOrderGen.__type_params__[0],
        events_plain,
        DecOrderPlain.decs,
        DecOuterScope.captured,
        DecOuterScope.body_t is DecOuterScope.__type_params__[0],
        async_cls.captured,
        async_cls.body_t is async_cls.__type_params__[0],
        yielded,
        yield_cls.captured,
        yield_cls.body_t is yield_cls.__type_params__[0],
    )


print("class decorator order and scope:", testClassDecoratorOrderAndScope())


ClassGlobX = "global_ClassGlobX"


class ClassGlobalInTypeParams:
    global ClassGlobX
    locals()["ClassGlobX"] = "dict_ClassGlobX"

    class Inner[T](KwCaptureBase, x=ClassGlobX):
        pass

    class InnerShadow[ClassGlobX](KwCaptureBase, x=ClassGlobX):
        body = ClassGlobX

    def m_other[T](self, a: ClassGlobX):
        return T

    def m_shadow[ClassGlobX](self, a: ClassGlobX):
        return ClassGlobX


class ClassGlobalNoDict:
    global ClassGlobX

    class InnerShadow[ClassGlobX](KwCaptureBase, x=ClassGlobX):
        body = ClassGlobX

    def m_shadow[ClassGlobX](self, a: ClassGlobX):
        return ClassGlobX


print(
    "class global in type params:",
    ClassGlobalInTypeParams.Inner.saved_kw["x"],
    ClassGlobalInTypeParams.InnerShadow.saved_kw["x"],
    ClassGlobalInTypeParams.InnerShadow.body
    is ClassGlobalInTypeParams.InnerShadow.__type_params__[0],
    ClassGlobalInTypeParams.m_other.__annotations__["a"],
    ClassGlobalInTypeParams.m_shadow.__annotations__["a"],
    ClassGlobalNoDict.InnerShadow.saved_kw["x"]
    is ClassGlobalNoDict.InnerShadow.__type_params__[0],
    ClassGlobalNoDict.m_shadow.__annotations__["a"]
    is ClassGlobalNoDict.m_shadow.__type_params__[0],
    ClassGlobalNoDict.m_shadow.__annotations__["a"],
)


if sys.version_info >= (3, 14):
    import annotationlib
    import inspect

    def checkEvalFn(label, fn, check_value=True):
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
            "pep749 eval:",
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

    type Pep749Plain = list[int]
    type Pep749Gen[T: list[T], U: (int, str)] = dict[T, U]
    type Pep749Forward[T: UndefBound, U: (UndefC1, UndefC2)] = dict[T, UndefVal]
    type Pep749Tree[T] = T | list[Pep749Tree[T]]

    class Pep749ClassScope:
        LocalT = int
        type Alias[T] = list[LocalT]
        type AliasShadow[LocalT] = list[LocalT]

        def m[T: list[LocalT], U: (LocalT, str)](self, x: T, y: LocalT) -> U:
            return x

    checkEvalFn("plain", Pep749Plain.evaluate_value)
    checkEvalFn("gen_val", Pep749Gen.evaluate_value)
    checkEvalFn("gen_bound", Pep749Gen.__type_params__[0].evaluate_bound)
    checkEvalFn("gen_constraints", Pep749Gen.__type_params__[1].evaluate_constraints)
    checkEvalFn("fwd_val", Pep749Forward.evaluate_value, check_value=False)
    checkEvalFn(
        "fwd_bound",
        Pep749Forward.__type_params__[0].evaluate_bound,
        check_value=False,
    )
    checkEvalFn(
        "fwd_constraints",
        Pep749Forward.__type_params__[1].evaluate_constraints,
        check_value=False,
    )
    checkEvalFn("tree", Pep749Tree.evaluate_value)
    checkEvalFn("cls_alias", Pep749ClassScope.Alias.evaluate_value)
    checkEvalFn("cls_alias_shadow", Pep749ClassScope.AliasShadow.evaluate_value)
    checkEvalFn("cls_m_bound", Pep749ClassScope.m.__type_params__[0].evaluate_bound)
    checkEvalFn(
        "cls_m_constraints",
        Pep749ClassScope.m.__type_params__[1].evaluate_constraints,
    )

    class StrFmtGeneric[T]:
        x: T
        y: list[T]
        z: UndefClassAnn

        def m(self, a: T, b: UndefMethodAnn) -> list[T]:
            return [a]

    class StrFmtShadow[T]:
        T = int
        x: T

        def m[U](self, a: T, b: U) -> dict[T, U]:
            return {a: b}

    def makeStrFmtClosure():
        OuterAnn = int

        class StrFmtClosureCls:
            x: OuterAnn
            y: UndefOuter

            def m(self, a: OuterAnn, b: UndefOuter):
                return a

        return StrFmtClosureCls

    StrFmtClosure = makeStrFmtClosure()
    for label, target in (
        ("gen_cls", StrFmtGeneric),
        ("gen_m", StrFmtGeneric.m),
        ("shadow_cls", StrFmtShadow),
        ("shadow_m", StrFmtShadow.m),
        ("closure_cls", StrFmtClosure),
        ("closure_m", StrFmtClosure.m),
    ):
        print(
            "annotationlib string/fwd:",
            label,
            annotationlib.get_annotations(target, format=annotationlib.Format.STRING),
            annotationlib.get_annotations(
                target, format=annotationlib.Format.FORWARDREF
            ),
        )

    type ForceCCompAlias = [i for i in (1, 2)]

    def forceCCompAnnotate(x: [i for i in (1, 2)]):
        return x

    for fmt in (
        annotationlib.Format.VALUE,
        annotationlib.Format.FORWARDREF,
        annotationlib.Format.STRING,
    ):
        print(
            "force_c comp eval/ann:",
            fmt.name,
            repr(
                annotationlib.call_evaluate_function(
                    ForceCCompAlias.evaluate_value, fmt
                )
            ),
            repr(annotationlib.get_annotations(forceCCompAnnotate, format=fmt)),
        )

    def testAnnotateArgCollision():
        _annotate_argument = int
        _annotate_argument_1 = str

        def gen[_annotate_argument: list[_annotate_argument]]():
            return _annotate_argument

        type Alias = dict[_annotate_argument, _annotate_argument_1]

        def fn(x: _annotate_argument, y: _annotate_argument_1):
            return x, y

        return (
            gen.__type_params__[0].evaluate_bound(),
            annotationlib.call_evaluate_function(
                gen.__type_params__[0].evaluate_bound, annotationlib.Format.FORWARDREF
            ),
            annotationlib.call_evaluate_function(
                gen.__type_params__[0].evaluate_bound, annotationlib.Format.STRING
            ),
            Alias.evaluate_value(),
            annotationlib.call_evaluate_function(
                Alias.evaluate_value, annotationlib.Format.STRING
            ),
            annotationlib.get_annotations(fn, format=annotationlib.Format.VALUE),
            annotationlib.get_annotations(fn, format=annotationlib.Format.STRING),
        )

    print("annotate arg name collision:", testAnnotateArgCollision())

    _annotate_argument = int

    def modAnnotateArgCollision(x: _annotate_argument):
        return x

    class ModAnnotateArgCollisionClass:
        x: _annotate_argument

    print(
        "module annotate arg collision:",
        annotationlib.get_annotations(
            modAnnotateArgCollision, format=annotationlib.Format.VALUE
        ),
        annotationlib.get_annotations(
            modAnnotateArgCollision, format=annotationlib.Format.STRING
        ),
        annotationlib.get_annotations(
            ModAnnotateArgCollisionClass, format=annotationlib.Format.VALUE
        ),
        annotationlib.get_annotations(
            ModAnnotateArgCollisionClass, format=annotationlib.Format.STRING
        ),
    )

    type QualModLam = lambda: 1
    type QualModGenLam[T] = lambda: T
    type QualModNestedLam[T] = lambda: (lambda: T)

    def qualFuncAnn(x: lambda: 1):
        return x

    def qualGenFuncAnn[T](x: lambda: T):
        return x

    class QualClsAnn:
        x: lambda: 1

    class QualGenClsAnn[T]:
        x: lambda: T

        def plainMethod(self, a: lambda: T):
            return a

    def makeQualNestedLambdas():
        type LocalLam = lambda: 1
        type LocalGenLam[T] = lambda: T

        def innerAnn(x: lambda: 1):
            return x

        def innerGenAnn[T](x: lambda: T):
            return x

        global GlobQualGenFn, GlobQualGenAlias, GlobQualCls

        def GlobQualGenFn[T](x: lambda: T):
            return x

        type GlobQualGenAlias[T] = lambda: T

        class GlobQualCls:
            x: lambda: 1

        return (
            LocalLam.__value__.__qualname__,
            LocalGenLam.__value__.__qualname__,
            innerAnn.__annotations__["x"].__qualname__,
            innerGenAnn.__annotations__["x"].__qualname__,
            GlobQualGenFn.__annotations__["x"].__qualname__,
            GlobQualGenAlias.__value__.__qualname__,
            GlobQualCls.__annotations__["x"].__qualname__,
        )

    print(
        "nested lambda qualnames:",
        QualModLam.__value__.__qualname__,
        QualModGenLam.__value__.__qualname__,
        QualModNestedLam.__value__.__qualname__,
        QualModNestedLam.__value__().__qualname__,
        qualFuncAnn.__annotations__["x"].__qualname__,
        qualGenFuncAnn.__annotations__["x"].__qualname__,
        QualClsAnn.__annotations__["x"].__qualname__,
        QualGenClsAnn.__annotations__["x"].__qualname__,
        QualGenClsAnn.plainMethod.__annotations__["a"].__qualname__,
        annotationlib.call_evaluate_function(
            QualModGenLam.evaluate_value, annotationlib.Format.STRING
        ),
        makeQualNestedLambdas(),
    )

    class _Stringifier(dict):
        pass

    class UserStringifierMeta(type):
        @classmethod
        def __prepare__(mcls, name, bases):
            return _Stringifier()

    class UserStringifierClass(metaclass=UserStringifierMeta):
        LocalType = int
        type Alias = LocalType
        attr: LocalType

    print(
        "user _Stringifier mapping:",
        UserStringifierClass.Alias.__value__,
        annotationlib.call_evaluate_function(
            UserStringifierClass.Alias.evaluate_value, annotationlib.Format.STRING
        ),
        annotationlib.get_annotations(
            UserStringifierClass, format=annotationlib.Format.VALUE
        ),
        annotationlib.get_annotations(
            UserStringifierClass, format=annotationlib.Format.STRING
        ),
    )

    class _SliceBox:
        def __class_getitem__(cls, item):
            return item

    def shadowedConstBuiltins[float, complex, set, slice](
        a: 1e309,
        b: -1e309,
        c: 1e309j,
        d: {1} - {1},
        e: _SliceBox[1:2, 3:4],
        f: (float, complex, set, slice),
    ):
        return a, b, c, d, e, f

    print(
        "shadowed const builtins:",
        annotationlib.get_annotations(
            shadowedConstBuiltins, format=annotationlib.Format.VALUE
        ),
    )

    def testClonedDeferredInFinally(flag):
        result = []
        try:
            if flag:
                return result
        finally:
            type FinAlias[T] = list[T]

            def finAnn(x: int):
                return x

            result.append(
                (
                    FinAlias.evaluate_value(),
                    annotationlib.get_annotations(
                        finAnn, format=annotationlib.Format.VALUE
                    ),
                )
            )
        return result

    print(
        "cloned deferred in finally:",
        testClonedDeferredInFinally(True),
        testClonedDeferredInFinally(False),
    )

    CondErrFlagT = True
    CondErrFlagF = False

    type CondErrT = 1 / 0 if CondErrFlagT else int
    type CondErrF = 1 / 0 if CondErrFlagF else int
    type CondErrU = 1 / 0 if UndefCondErrFlag else int
    type CondElseErr = int if CondErrFlagF else 1 / 0

    def condAnnT(x: 1 / 0 if CondErrFlagT else int):
        return x

    def condAnnF(x: 1 / 0 if CondErrFlagF else int):
        return x

    def condAnnU(x: 1 / 0 if UndefCondErrFlag else int):
        return x

    for label, alias in (
        ("CondErrT", CondErrT),
        ("CondErrF", CondErrF),
        ("CondErrU", CondErrU),
        ("CondElseErr", CondElseErr),
    ):
        for fmt in (
            annotationlib.Format.VALUE,
            annotationlib.Format.FORWARDREF,
            annotationlib.Format.STRING,
        ):
            try:
                res = repr(
                    annotationlib.call_evaluate_function(alias.evaluate_value, fmt)
                )
            except Exception as exc:
                res = (type(exc).__name__, str(exc))
            print("cond raise eval:", label, fmt.name, res)

    for label, fn in (
        ("condAnnT", condAnnT),
        ("condAnnF", condAnnF),
        ("condAnnU", condAnnU),
    ):
        for fmt in (
            annotationlib.Format.VALUE,
            annotationlib.Format.FORWARDREF,
            annotationlib.Format.STRING,
        ):
            try:
                res = repr(annotationlib.get_annotations(fn, format=fmt))
            except Exception as exc:
                res = (type(exc).__name__, str(exc))
            print("cond raise ann:", label, fmt.name, res)

    def annSigPlain(x: int) -> str:
        return str(x)

    class AnnSigClass:
        x: int

    def makeAnnSigFormatClosure():
        format = int

        def inner(x: format):
            return x

        return inner

    annSigFormatClosure = makeAnnSigFormatClosure()

    def annSigGenFormat[format](x: format):
        return x

    for label, ann in (
        ("plain", annSigPlain.__annotate__),
        ("class", AnnSigClass.__annotate__),
        ("closure_format", annSigFormatClosure.__annotate__),
        ("gen_format", annSigGenFormat.__annotate__),
    ):
        code = ann.__code__
        try:
            ann(format=1)
            kw_res = "unexpected_ok"
        except TypeError as exc:
            kw_res = ("TypeError", "positional-only" in str(exc))
        print(
            "annotate sig:",
            label,
            code.co_varnames,
            code.co_argcount,
            code.co_posonlyargcount,
            ann.__defaults__,
            str(inspect.signature(ann)),
            kw_res,
            ann(1),
            annotationlib.call_annotate_function(ann, annotationlib.Format.STRING),
        )


if sys.version_info >= (3, 15):
    type ModQualAlias[T] = list[T]

    class QualnameAliasHolder:
        type Pub = int
        type PubGen[T] = list[T]
        type __Priv = int
        type __PrivGen[T] = list[T]

        global GlobalQualAliasInClass
        type GlobalQualAliasInClass = int

    def makeFuncQualAliases():
        type LocalAlias[T] = list[T]

        class Inner:
            type __Priv = str

        return LocalAlias, Inner._Inner__Priv

    local_qual_alias, inner_priv_alias = makeFuncQualAliases()
    for label, alias in (
        ("mod", ModQualAlias),
        ("pub", QualnameAliasHolder.Pub),
        ("pub_gen", QualnameAliasHolder.PubGen),
        ("priv", QualnameAliasHolder._QualnameAliasHolder__Priv),
        ("priv_gen", QualnameAliasHolder._QualnameAliasHolder__PrivGen),
        ("global_in_cls", GlobalQualAliasInClass),
        ("func_local", local_qual_alias),
        ("func_inner_priv", inner_priv_alias),
    ):
        print(
            "type alias qualname 3.15:",
            label,
            alias.__name__,
            alias.__qualname__,
            alias.evaluate_value.__name__,
            alias.evaluate_value.__qualname__,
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
