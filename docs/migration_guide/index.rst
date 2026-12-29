Migration Guide
===============

.. note::
   This guide is for an unrelease version of polyfactory.

Deprecated in v3.6
------------------

Passing or setting the ``children`` of a ``FieldMeta`` emits a ``DeprecationWarning`` and will be an error in v4.
``FieldMeta.from_type`` and ``FieldMeta.replace`` create them from the annotation, so put their constraints there, e.g.
``FieldMeta.from_type(list[Annotated[int, Gt(1)]])``.

Reading ``children`` is still supported. It will be a tuple in v4, so don't rely on it being a list.

``FieldMeta`` will be immutable in v4. Setting its other attributes doesn't emit a warning yet, but will be an error too.
Create a changed copy with ``FieldMeta.replace`` instead:

.. code-block:: python

    # Before
    field_meta.constraints = {"min_length": 3}

    # After
    field_meta = field_meta.replace(constraints={"min_length": 3})

Reading ``FieldMeta.type_args`` emits a ``DeprecationWarning`` and it will be removed in v4. Use ``FieldMeta.children`` for
the types a value contains, or ``typing.get_args(field_meta.type)`` for all arguments.

Pass the arguments of ``FieldMeta.from_type`` after ``annotation`` by name, as removing ``children`` in v4 changes their
positions.

``FieldMeta.from_type(..., constraints={})`` now means no constraints. Before v3.6 it read them from the annotation, as
``constraints=None`` still does.

Migrating from v2 to v3
-----------------------

For v2 to v3 migration, this is largely deprecation internal parameters and updating defaults to be more aligned with common use cases.

SQLAlchemyFactory Default Changes
---------------------------------

In the latest version, we've made changes to the default behavior of SQLAlchemyFactory to better align with common use cases. Here are the key changes and how to migrate:

Default Relationship Behavior
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

**Before:**

- ``__set_relationships__`` defaulted to ``False``
- Relationships were not automatically populated unless explicitly enabled

**After:**

- ``__set_relationships__`` now defaults to ``True``
- Relationships are automatically populated by default

To maintain the previous behavior, explicitly set ``__set_relationships__ = False`` on your factory.

Model Validation Behavior
-------------------------

**Before:**

- ``__check_model__`` defaulted to ``False``
- Model structure validation was disabled by default

**After:**

- ``__check_model__`` now defaults to ``True``
- Model structure validation is enabled by default
- This helps catch potential issues with model definitions early

To maintain the previous behavior, explicitly set ``__check_model__ = False`` on your factory.

Fixture Field Removal
---------------------

The ``polyfactory.fields.Fixture`` field has been removed in v3. This was a legacy field that was used to define factory behavior through a separate ``pytest`` fixture.

Instead, all factories can be used directly as `factories as fields <https://polyfactory.litestar.dev/latest/usage/fields.html#factories-as-fields>`_. For batch usage, this can be combined with ``Use`` or similar.

Internal Parameter Changes
--------------------------

Several internal parameters have been removed or changed in v3 to simplify ``FieldMeta`` and typing utils to be deterministic. Usage of ``random.Random`` parameters should be removed as per warning emitted.
