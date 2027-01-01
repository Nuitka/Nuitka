#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


# nuitka-project: --mode=standalone
# nuitka-project: --enable-plugin=dill-compat

# nuitka-skip-unless-imports: dill

import pickle
import sys
from collections import namedtuple

import dill

dill.settings["recurse"] = True


def something():
    return 49


def something2():
    return 51


# test classdefs
class _class:
    def _method(self):
        return something()

    def _method2(self):
        return something2()

    def ok(self):
        return True

    def fail(self):
        return False

    def empty(self):
        return None

    def constant(self):
        return 37


class _class2:
    def __call__(self):
        pass

    def ok(self):
        return True


class _newclass(object):
    def _method(self):
        pass

    def ok(self):
        return True


class _newclass2(object):
    def __call__(self):
        pass

    def ok(self):
        return True


class _meta(type):
    pass


def __call__(self):
    pass


def ok(self):
    return True


_mclass = _meta("_mclass", (object,), {"__call__": __call__, "ok": ok})

del __call__
del ok

o = _class()
oc = _class2()
n = _newclass()
nc = _newclass2()
m = _mclass()


# test pickles for class instances
def test_class_instances():
    assert dill.pickles(o)
    assert dill.pickles(oc)
    assert dill.pickles(n)
    assert dill.pickles(nc)
    assert dill.pickles(m)


def test_class_objects():
    # TODO: Should not modify the globals, that is not a good test.

    clslist = [_class, _class2, _newclass, _newclass2, _mclass]
    objlist = [o, oc, n, nc, m]
    _clslist = [dill.dumps(obj) for obj in clslist]
    _objlist = [dill.dumps(obj) for obj in objlist]

    for obj in clslist:
        globals().pop(obj.__name__)
    del clslist
    for obj in ["o", "oc", "n", "nc"]:
        globals().pop(obj)
    del objlist
    del obj

    for obj, cls in zip(_objlist, _clslist):
        _cls = dill.loads(cls)
        _obj = dill.loads(obj)
        assert _obj.ok()
        assert _cls.ok(_cls())
        if _cls.__name__ == "_mclass":
            assert type(_cls).__name__ == "_meta"


# test NoneType
def test_none():
    assert dill.pickles(type(None))


Z = namedtuple("Z", ["a", "b"])
Zi = Z(0, 1)
X = namedtuple("Y", ["a", "b"])
X.__name__ = "X"
if hex(sys.hexversion) >= "0x30300f0":
    X.__qualname__ = "X"  # XXX: name must 'match' or fails to pickle
Xi = X(0, 1)
Bad = namedtuple("FakeName", ["a", "b"])
Badi = Bad(0, 1)


# test namedtuple
def test_namedtuple():
    assert Z is dill.loads(dill.dumps(Z))
    assert Zi == dill.loads(dill.dumps(Zi))
    assert X is dill.loads(dill.dumps(X))
    assert Xi == dill.loads(dill.dumps(Xi))
    assert Bad is not dill.loads(dill.dumps(Bad))
    assert Bad._fields == dill.loads(dill.dumps(Bad))._fields
    assert tuple(Badi) == tuple(dill.loads(dill.dumps(Badi)))


def test_array_nested():
    try:
        import numpy as np

        x = np.array([1])
        y = (x,)
        dill.dumps(x)
        assert y == dill.loads(dill.dumps(y))

    except ImportError:
        pass


def test_array_subclass():
    try:
        import numpy as np

        class TestArray(np.ndarray):
            def __new__(cls, input_array, color):
                obj = np.asarray(input_array).view(cls)
                obj.color = color
                return obj

            def __array_finalize__(self, obj):
                if obj is None:
                    return
                if isinstance(obj, type(self)):
                    self.color = obj.color

            def __getnewargs__(self):
                return np.asarray(self), self.color

        a1 = TestArray(np.zeros(100), color="green")
        assert dill.pickles(a1)
        assert a1.__dict__ == dill.copy(a1).__dict__

        a2 = a1[0:9]
        assert dill.pickles(a2)
        assert a2.__dict__ == dill.copy(a2).__dict__

        class TestArray2(np.ndarray):
            color = "blue"

        a3 = TestArray2([1, 2, 3, 4, 5])
        a3.color = "green"
        assert dill.pickles(a3)
        assert a3.__dict__ == dill.copy(a3).__dict__

    except ImportError:
        pass


def test_method_decorator():
    class A(object):
        @classmethod
        def test(cls):
            pass

    a = A()

    res = dill.dumps(a)
    new_obj = dill.loads(res)
    new_obj.__class__.test()


# test slots
class Y(object):
    __slots__ = ["y"]

    def __init__(self, y):
        self.y = y


value = 123
y = Y(value)


def test_slots():
    assert dill.pickles(Y)
    assert dill.pickles(y)
    assert dill.pickles(Y.y)
    assert dill.copy(y).y == value


def test_member_functions():
    my_obj = _class()

    print("Original:")

    print(my_obj._method())
    print(my_obj._method2())
    print(my_obj.ok())
    print(my_obj.fail())
    print(my_obj.empty())
    print(my_obj.constant())

    s = dill.dumps(my_obj)
    pickled_obj = dill.loads(s)

    print("Pickled back:")

    print(pickled_obj._method())
    print(pickled_obj._method2())
    print(pickled_obj.ok())
    print(pickled_obj.fail())
    print(pickled_obj.empty())
    print(pickled_obj.constant())


def test_nested_functions():
    z = 44

    def nested():
        return 42

    def nested2(defaulted=43, defaulted2=44):
        return defaulted

    def nested3():
        return z

    s = dill.dumps(nested)
    pickled_obj = dill.loads(s)

    s = dill.dumps(nested2)
    pickled_obj2 = dill.loads(s)

    s = dill.dumps(nested3)
    pickled_obj3 = dill.loads(s)

    print("called nested without args", pickled_obj())
    print("called nested with default args", pickled_obj2())
    print("called nested with closure values", pickled_obj3())

    nested2.__defaults__ = ()
    restored = dill.loads(dill.dumps(nested2))
    assert restored is not nested2
    assert restored.__defaults__ == ()
    assert restored(1, 2) == 1

    print("out")


def test_uncompiled_closures():
    namespace = globals()
    exec(
        """
def make_closure(x):
    return lambda: x

def make_empty_cell():
    def f():
        return v
    if False:
        v = None
    return f.__closure__[0]

def make_counter():
    n = 0
    def inc():
        nonlocal n
        n += 1
        return n
    def get():
        return n
    return inc, get

def make_fact():
    def fact(n):
        return 1 if n < 2 else n * fact(n - 1)
    return fact
""",
        namespace,
    )
    make_closure = namespace["make_closure"]

    def make_compiled_closure(x):
        return lambda: x

    def copy(value, protocol):
        return dill.loads(dill.dumps(value, protocol=protocol))

    for recurse in (False, True):
        dill.settings["recurse"] = recurse

        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            cell = make_closure(45).__closure__[0]
            restored = copy(cell, protocol)
            assert type(restored) is type(cell)
            assert restored.cell_contents == 45
            assert copy(make_closure(46), protocol)() == 46

            empty = copy(namespace["make_empty_cell"](), protocol)
            assert type(empty) is type(cell)
            try:
                empty.cell_contents
            except ValueError:
                pass
            else:
                assert False, empty

            inc, get = copy(namespace["make_counter"](), protocol)
            assert inc.__closure__[0] is get.__closure__[0]
            inc()
            assert get() == 1

            compiled_cell = make_compiled_closure(47).__closure__[0]
            restored = copy(make_closure(compiled_cell).__closure__[0], protocol)
            assert type(restored) is type(cell)
            assert type(restored.cell_contents) is type(compiled_cell)
            assert restored.cell_contents.cell_contents == 47

            restored = copy(make_compiled_closure(cell).__closure__[0], protocol)
            assert type(restored) is type(compiled_cell)
            assert type(restored.cell_contents) is type(cell)

            # Recursion limit of "dill" itself with "recurse" enabled.
            if not recurse:
                assert copy(namespace["make_fact"](), protocol)(5) == 120

    dill.settings["recurse"] = True
    print("uncompiled closures OK")


# Doesn't work for Python2, but right now we don't aim to
# fix this unless a commercial user requests it.
if str is not bytes:
    test_nested_functions()
    test_uncompiled_closures()

test_member_functions()
test_class_instances()
if False:
    test_class_objects()
test_none()
test_namedtuple()
test_array_nested()
test_array_subclass()
test_method_decorator()
test_slots()

print("OK.")

#     Python test originally created or extracted from other peoples work. The
#     parts from me are licensed as below. It is at least Free Software where
#     it's copied from other people. In these cases, that will normally be
#     indicated.
#
#     Licensed under the Apache License, Version 2.0 (the "License");
#     you may not use this file except in compliance with the License.
#     You may obtain a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#     Unless required by applicable law or agreed to in writing, software
#     distributed under the License is distributed on an "AS IS" BASIS,
#     WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#     See the License for the specific language governing permissions and
#     limitations under the License.
