#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Generic tests, cover most important forms of them."""

# Tests are dirty on purpose.
#
# pylint: disable=redefined-outer-name,used-before-assignment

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
    ("mixed", mixedTupleConstraint),
    ("class", ConstTupleClass),
    ("alias", ConstTupleAlias),
):
    tp = obj.__type_params__[0]
    print("const tuple typevar:", label, repr(tp.__bound__), repr(tp.__constraints__))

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
