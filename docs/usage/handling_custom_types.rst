Handling Custom Types
=====================

Sometimes you need to handle custom types, either from 3rd party libraries or from your own codebase. To achieve this,
you can extend what's referred as the `providers_map`:

.. literalinclude:: /examples/handling_custom_types/test_example_1.py
    :caption: Extending the provider map
    :language: python

In the above example we override the `get_provider_map` class method, which maps types to callables. Each callable in the map
returns an appropriate mock value for the type. In the above example, an instance of `CustomSecret` with the hardcoded
string 'jeronimo'.

Add a Type Provider
-------------------
Alternatively, you can add a provider for your custom type to `BaseFactory`.

.. literalinclude:: /examples/handling_custom_types/test_example_3.py
    :caption: Creating a custom type factory using add_provider
    :language: python

Use the Field in a Provider
---------------------------
A provider takes no arguments, so it doesn't know which field it creates a value for. Wrap a function in ``FieldProvider``
to receive a ``ProviderInfo`` with the field, its model, and the factory's ``random`` and ``faker``. It works in the provider map and
with ``add_provider``.

.. literalinclude:: /examples/handling_custom_types/test_example_4.py
    :caption: Choosing a value by the name of the field
    :language: python

Other providers are ignored for literals, enums, fields with constraints, and types with arguments such as ``Box[int]`` if
the provider is for ``Box``. A ``FieldProvider`` is used for all of them, so it has to respect the constraints itself.

Call ``info.create_default()`` for the value that the field would have without any ``FieldProvider``. It respects the constraints. Call
``info.create_value()`` to create a nested value, e.g. from ``info.field_meta.children`` for the item of a ``Box[int]``. The items of a
collection have the name of the field, so a provider that checks for ``tags`` is also used for each item of ``tags: list[str]``.

The name of the field and its model are enough to create IDs with a prefix.

.. literalinclude:: /examples/handling_custom_types/test_example_5.py
    :caption: IDs with a prefix
    :language: python

A provider for an enum can leave out members. This also applies inside other types.

.. literalinclude:: /examples/handling_custom_types/test_example_6.py
    :caption: Some members of an enum
    :language: python

``info.field_meta.constraints`` can be used to adapt a value to the field.

.. literalinclude:: /examples/handling_custom_types/test_example_7.py
    :caption: A name that fits the constraints
    :language: python

One provider for a generic type creates its items for any type argument.

.. literalinclude:: /examples/handling_custom_types/test_example_8.py
    :caption: A provider for a generic type
    :language: python

Creating Custom Base Factories
------------------------------

The above works great when you need to do this in a localised fashion, but if you need to use some custom types in many
places it will lead to unnecessary duplication. The solution for this is to create a custom base factory, in this case
for handling dataclasses:

.. literalinclude:: /examples/handling_custom_types/test_example_2.py
    :caption: Creating a custom dataclass factory with extended provider map
    :language: python

.. note::
    If extra configs values are defined for custom base classes, then ``__config_keys__`` should be extended so
    that these values are correctly passed onto to concrete factories.
