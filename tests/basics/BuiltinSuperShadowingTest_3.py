#     Copyright 2026, Kay Hayen, mailto:kay.hayen@gmail.com find license text at end of file


"""Test zero-argument super() when the name is shadowed by a variable."""

import builtins
from builtins import super


class Base:
    def value(self):
        return 42

    def items(self):
        return [1, 2]


class super(builtins.super):
    pass


class ModuleSuper(Base):
    def plain(self):
        proxy = super()
        return (
            type(proxy) is super,
            proxy.__self__ is self,
            proxy.__thisclass__ is ModuleSuper,
            proxy.value(),
        )

    def deleted_arg(self):
        del self
        try:
            return super()
        except Exception as exc:
            return "%s: %s" % (type(exc).__name__, exc)

    def local_shadow(self):
        class super(builtins.super):
            pass

        proxy = super()
        return type(proxy) is super, proxy.__self__ is self

    def callable_shadow(self):
        def super():
            return "called"

        return super()

    def conditional_deleted_callable(self, flag):
        def super():
            return "called"

        if flag:
            del self

        return super()

    def conditional_deleted_super(self, flag):
        if flag:
            del self

        try:
            proxy = super()
        except Exception as exc:
            return type(exc).__name__, str(exc)

        return proxy.__self__ is self

    def deleted_arg_context(self):
        try:
            try:
                raise ValueError("context")
            except ValueError:
                del self
                return super()
        except Exception as exc:
            return type(exc).__name__, str(exc), type(exc.__context__).__name__

    def conditional_deleted_arg_context(self, flag):
        try:
            try:
                raise ValueError("context")
            except ValueError:
                if flag:
                    del self
                return super()
        except Exception as exc:
            return type(exc).__name__, str(exc), type(exc.__context__).__name__

    def comprehension_shadow(self):
        results = []

        try:
            results.append([super().value() for _ in range(1)])
        except Exception as exc:
            results.append("%s: %s" % (type(exc).__name__, exc))

        try:
            results.append([x for x in super().items()])
        except Exception as exc:
            results.append("%s: %s" % (type(exc).__name__, exc))

        try:
            results.append(list(x for x in super().items()))
        except Exception as exc:
            results.append("%s: %s" % (type(exc).__name__, exc))

        return tuple(results)

    def gen_body_shadow(self):
        try:
            return list(super().value() for _ in range(1))
        except Exception as exc:
            return type(exc).__name__, str(exc)


print("ModuleSuper.plain")
print("  ->", ModuleSuper().plain())
print("ModuleSuper.deleted_arg")
print("  ->", ModuleSuper().deleted_arg())
print("ModuleSuper.local_shadow")
print("  ->", ModuleSuper().local_shadow())
print("ModuleSuper.callable_shadow")
print("  ->", ModuleSuper().callable_shadow())
print("ModuleSuper.conditional_deleted_callable(True)")
print("  ->", ModuleSuper().conditional_deleted_callable(True))
print("ModuleSuper.conditional_deleted_callable(False)")
print("  ->", ModuleSuper().conditional_deleted_callable(False))
print("ModuleSuper.conditional_deleted_super(True)")
print("  ->", ModuleSuper().conditional_deleted_super(True))
print("ModuleSuper.conditional_deleted_super(False)")
print("  ->", ModuleSuper().conditional_deleted_super(False))
print("ModuleSuper.deleted_arg_context")
print("  ->", ModuleSuper().deleted_arg_context())
print("ModuleSuper.conditional_deleted_arg_context(True)")
print("  ->", ModuleSuper().conditional_deleted_arg_context(True))
print("ModuleSuper.comprehension_shadow")
print("  ->", ModuleSuper().comprehension_shadow())
print("ModuleSuper.gen_body_shadow")
print("  ->", ModuleSuper().gen_body_shadow())
try:
    print("Module level shadowed super() ->", super())
except Exception as exc:
    print("Module level shadowed super() -> %s: %s" % (type(exc).__name__, exc))


del super
super = builtins.super


class ModuleBuiltinAlias(Base):
    def plain(self):
        return super().__self__ is self


print("ModuleBuiltinAlias.plain")
print("  ->", ModuleBuiltinAlias().plain())


del super


def super():
    return "module called"


print("Module level callable shadow ->", super())


del super


class ImportedSuper(Base):
    def plain(self):
        return super().__self__ is self


print("ImportedSuper.plain")
print("  ->", ImportedSuper().plain())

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
