from unittest.mock import patch

import pytest
from django.test import TestCase

from rest_framework import serializers
from tests.models import (
    ForeignKeySource, ForeignKeySourceWithLimitedChoices,
    ForeignKeySourceWithQLimitedChoices, ForeignKeyTarget, ManyToManySource,
    ManyToManyTarget, NullableForeignKeySource, NullableOneToOneSource,
    NullableUUIDForeignKeySource, OneToOnePKSource, OneToOneTarget,
    UUIDForeignKeyTarget
)


# ManyToMany
class ManyToManyTargetSerializer(serializers.ModelSerializer):
    class Meta:
        model = ManyToManyTarget
        fields = ('id', 'name', 'sources')


class ManyToManySourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ManyToManySource
        fields = ('id', 'name', 'targets')


# ForeignKey
class ForeignKeyTargetSerializer(serializers.ModelSerializer):
    class Meta:
        model = ForeignKeyTarget
        fields = ('id', 'name', 'sources')


class ForeignKeyTargetCallableSourceSerializer(serializers.ModelSerializer):
    first_source = serializers.PrimaryKeyRelatedField(
        source='get_first_source',
        read_only=True,
    )

    class Meta:
        model = ForeignKeyTarget
        fields = ('id', 'name', 'first_source')


class ForeignKeyTargetPropertySourceSerializer(serializers.ModelSerializer):
    first_source = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = ForeignKeyTarget
        fields = ('id', 'name', 'first_source')


class ForeignKeySourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ForeignKeySource
        fields = ('id', 'name', 'target')


class ForeignKeySourceWithLimitedChoicesSerializer(serializers.ModelSerializer):
    class Meta:
        model = ForeignKeySourceWithLimitedChoices
        fields = ("id", "target")


# Nullable ForeignKey
class NullableForeignKeySourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = NullableForeignKeySource
        fields = ('id', 'name', 'target')


# Nullable UUIDForeignKey
class NullableUUIDForeignKeySourceSerializer(serializers.ModelSerializer):
    target = serializers.PrimaryKeyRelatedField(
        pk_field=serializers.UUIDField(),
        queryset=UUIDForeignKeyTarget.objects.all(),
        allow_null=True)

    class Meta:
        model = NullableUUIDForeignKeySource
        fields = ('id', 'name', 'target')


# Nullable OneToOne
class NullableOneToOneTargetSerializer(serializers.ModelSerializer):
    class Meta:
        model = OneToOneTarget
        fields = ('id', 'name', 'nullable_source')


class OneToOnePKSourceSerializer(serializers.ModelSerializer):

    class Meta:
        model = OneToOnePKSource
        fields = '__all__'


@pytest.mark.usefixtures("reset_sequences")
class PKManyToManyTests(TestCase):
    def setUp(self):
        for idx in range(1, 4):
            target = ManyToManyTarget(name='target-%d' % idx)
            target.save()
            source = ManyToManySource(name='source-%d' % idx)
            source.save()
            for target in ManyToManyTarget.objects.all():
                source.targets.add(target)

    def test_many_to_many_retrieve(self):
        queryset = ManyToManySource.objects.order_by('pk')
        serializer = ManyToManySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'targets': [1]},
            {'id': 2, 'name': 'source-2', 'targets': [1, 2]},
            {'id': 3, 'name': 'source-3', 'targets': [1, 2, 3]}
        ]
        with self.assertNumQueries(4):
            assert serializer.data == expected

    def test_many_to_many_retrieve_prefetch_related(self):
        queryset = ManyToManySource.objects.all().prefetch_related('targets')
        serializer = ManyToManySourceSerializer(queryset, many=True)
        with self.assertNumQueries(2):
            serializer.data

    def test_reverse_many_to_many_retrieve(self):
        queryset = ManyToManyTarget.objects.order_by('pk')
        serializer = ManyToManyTargetSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'target-1', 'sources': [1, 2, 3]},
            {'id': 2, 'name': 'target-2', 'sources': [2, 3]},
            {'id': 3, 'name': 'target-3', 'sources': [3]}
        ]
        with self.assertNumQueries(4):
            assert serializer.data == expected

    def test_many_to_many_update(self):
        data = {'id': 1, 'name': 'source-1', 'targets': [1, 2, 3]}
        instance = ManyToManySource.objects.get(pk=1)
        serializer = ManyToManySourceSerializer(instance, data=data)
        assert serializer.is_valid()
        serializer.save()
        assert serializer.data == data

        # Ensure source 1 is updated, and everything else is as expected
        queryset = ManyToManySource.objects.order_by('pk')
        serializer = ManyToManySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'targets': [1, 2, 3]},
            {'id': 2, 'name': 'source-2', 'targets': [1, 2]},
            {'id': 3, 'name': 'source-3', 'targets': [1, 2, 3]}
        ]
        assert serializer.data == expected

    def test_reverse_many_to_many_update(self):
        data = {'id': 1, 'name': 'target-1', 'sources': [1]}
        instance = ManyToManyTarget.objects.get(pk=1)
        serializer = ManyToManyTargetSerializer(instance, data=data)
        assert serializer.is_valid()
        serializer.save()
        assert serializer.data == data

        # Ensure target 1 is updated, and everything else is as expected
        queryset = ManyToManyTarget.objects.order_by('pk')
        serializer = ManyToManyTargetSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'target-1', 'sources': [1]},
            {'id': 2, 'name': 'target-2', 'sources': [2, 3]},
            {'id': 3, 'name': 'target-3', 'sources': [3]}
        ]
        assert serializer.data == expected

    def test_many_to_many_create(self):
        data = {'id': 4, 'name': 'source-4', 'targets': [1, 3]}
        serializer = ManyToManySourceSerializer(data=data)
        assert serializer.is_valid()
        obj = serializer.save()
        assert serializer.data == data
        assert obj.name == 'source-4'

        # Ensure source 4 is added, and everything else is as expected
        queryset = ManyToManySource.objects.order_by('pk')
        serializer = ManyToManySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'targets': [1]},
            {'id': 2, 'name': 'source-2', 'targets': [1, 2]},
            {'id': 3, 'name': 'source-3', 'targets': [1, 2, 3]},
            {'id': 4, 'name': 'source-4', 'targets': [1, 3]},
        ]
        assert serializer.data == expected

    def test_many_to_many_unsaved(self):
        source = ManyToManySource(name='source-unsaved')

        serializer = ManyToManySourceSerializer(source)

        expected = {'id': None, 'name': 'source-unsaved', 'targets': []}
        # no query if source hasn't been created yet
        with self.assertNumQueries(0):
            assert serializer.data == expected

    def test_reverse_many_to_many_create(self):
        data = {'id': 4, 'name': 'target-4', 'sources': [1, 3]}
        serializer = ManyToManyTargetSerializer(data=data)
        assert serializer.is_valid()
        obj = serializer.save()
        assert serializer.data == data
        assert obj.name == 'target-4'

        # Ensure target 4 is added, and everything else is as expected
        queryset = ManyToManyTarget.objects.order_by('pk')
        serializer = ManyToManyTargetSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'target-1', 'sources': [1, 2, 3]},
            {'id': 2, 'name': 'target-2', 'sources': [2, 3]},
            {'id': 3, 'name': 'target-3', 'sources': [3]},
            {'id': 4, 'name': 'target-4', 'sources': [1, 3]}
        ]
        assert serializer.data == expected

    def test_data_cannot_be_accessed_prior_to_is_valid(self):
        """Test that .data cannot be accessed prior to .is_valid for primary key serializers."""
        serializer = ManyToManySourceSerializer(
            data={'name': 'test-source', 'targets': [1]}
        )
        with pytest.raises(AssertionError):
            serializer.data


class PKManyRelatedFieldBulkValidationTests(TestCase):
    """`PrimaryKeyRelatedField(many=True)` should resolve all pks in a single
    query rather than one query per item (regression test for #9607)."""

    def setUp(self):
        self.pks = [
            ManyToManyTarget.objects.create(name='target-%d' % idx).pk
            for idx in range(1, 6)
        ]

    def _field(self, queryset=None):
        if queryset is None:
            queryset = ManyToManyTarget.objects.all()
        field = serializers.PrimaryKeyRelatedField(queryset=queryset, many=True)
        field.bind('targets', serializers.Serializer())
        return field

    def test_validation_uses_single_query(self):
        field = self._field()
        with self.assertNumQueries(1):
            field.run_validation(self.pks)

    def test_order_and_duplicates_preserved(self):
        field = self._field()
        order = [self.pks[2], self.pks[0], self.pks[0], self.pks[1]]
        result = field.run_validation(order)
        assert [obj.pk for obj in result] == order

    def test_string_pks_are_accepted(self):
        # HTML form input arrives as strings; must match int pks (#9607).
        field = self._field()
        result = field.run_validation([str(pk) for pk in self.pks])
        assert [obj.pk for obj in result] == self.pks

    def test_does_not_exist_error(self):
        missing = max(self.pks) + 1000
        serializer = ManyToManySourceSerializer(data={
            'name': 'source', 'targets': [self.pks[0], missing],
        })
        assert not serializer.is_valid()
        assert serializer.errors == {
            'targets': [f'Invalid pk "{missing}" - object does not exist.'],
        }
        assert serializer.errors['targets'][0].code == 'does_not_exist'

    def test_incorrect_type_error(self):
        serializer = ManyToManySourceSerializer(data={
            'name': 'source', 'targets': [self.pks[0], 'not-a-pk'],
        })
        assert not serializer.is_valid()
        assert serializer.errors == {
            'targets': ['Incorrect type. Expected pk value, received str.'],
        }
        assert serializer.errors['targets'][0].code == 'incorrect_type'

    def test_overflowing_pk_error(self):
        for value in (float('inf'), float('-inf')):
            serializer = ManyToManySourceSerializer(data={
                'name': 'source', 'targets': [self.pks[0], value],
            })
            with self.assertNumQueries(1):
                assert not serializer.is_valid()
            assert serializer.errors == {
                'targets': [f'Invalid pk "{value}" - object does not exist.'],
            }
            assert serializer.errors['targets'][0].code == 'does_not_exist'

    def test_queryset_filtering_is_respected(self):
        field = self._field(ManyToManyTarget.objects.exclude(pk=self.pks[1]))
        with pytest.raises(serializers.ValidationError) as exc_info:
            field.run_validation([self.pks[0], self.pks[1]])
        assert exc_info.value.get_codes() == ['does_not_exist']

    def test_pk_field_transform_is_applied(self):
        field = serializers.PrimaryKeyRelatedField(
            queryset=ManyToManyTarget.objects.all(), many=True,
            pk_field=serializers.IntegerField())
        field.bind('targets', serializers.Serializer())
        result = field.run_validation([str(self.pks[0]), str(self.pks[1])])
        assert [obj.pk for obj in result] == [self.pks[0], self.pks[1]]

    def test_error_details_match_per_item_with_pk_field(self):
        # The bulk path must report the same incorrect_type detail as the
        # per-item path, i.e. the type *after* pk_field transformation.
        child = serializers.PrimaryKeyRelatedField(
            queryset=ManyToManyTarget.objects.all(),
            pk_field=serializers.BooleanField())
        child.bind('targets', serializers.Serializer())
        field = serializers.PrimaryKeyRelatedField(
            queryset=ManyToManyTarget.objects.all(), many=True,
            pk_field=serializers.BooleanField())
        field.bind('targets', serializers.Serializer())
        with pytest.raises(serializers.ValidationError) as per_item:
            child.to_internal_value('true')
        with pytest.raises(serializers.ValidationError) as bulk:
            field.to_internal_value(['true'])
        assert bulk.value.detail == per_item.value.detail
        assert 'bool' in bulk.value.detail[0]

    def test_many_related_field_with_non_related_child(self):
        # Plain ManyRelatedField (not the PK many subclass) still validates
        # a non-related child with the per-item loop.
        field = serializers.ManyRelatedField(
            child_relation=serializers.IntegerField())
        field.bind('values', serializers.Serializer())
        assert field.to_internal_value([1, 2, 3]) == [1, 2, 3]

    def test_many_true_uses_primary_key_many_related_field(self):
        field = serializers.PrimaryKeyRelatedField(
            queryset=ManyToManyTarget.objects.all(), many=True)
        assert isinstance(field, serializers.PrimaryKeyManyRelatedField)

    def test_subclass_many_uses_per_item_to_internal_value(self):
        # Subclasses keep RelatedField.many_init so overridden
        # to_internal_value is still called for many=True (auvipy 79ea3de0).
        calls = []

        class TenantPKField(serializers.PrimaryKeyRelatedField):
            def to_internal_value(self, data):
                calls.append(data)
                return super().to_internal_value(data)

        field = TenantPKField(
            queryset=ManyToManyTarget.objects.all(), many=True)
        field.bind('targets', serializers.Serializer())
        assert isinstance(field, serializers.ManyRelatedField)
        assert not isinstance(field, serializers.PrimaryKeyManyRelatedField)
        result = field.run_validation([self.pks[0], self.pks[1]])
        assert calls == [self.pks[0], self.pks[1]]
        assert [obj.pk for obj in result] == [self.pks[0], self.pks[1]]

    def test_first_error_follows_input_order(self):
        # in_bulk + one filter(pk__in=...) probe for true misses (2 queries).
        field = self._field()
        missing = max(self.pks) + 1000
        with self.assertNumQueries(2):
            with pytest.raises(serializers.ValidationError) as exc_info:
                field.run_validation([missing, 'not-a-pk', self.pks[0]])
        assert exc_info.value.get_codes() == ['does_not_exist']
        with pytest.raises(serializers.ValidationError) as exc_info:
            field.run_validation(['not-a-pk', missing, self.pks[0]])
        assert exc_info.value.get_codes() == ['incorrect_type']

    def test_duplicate_invalid_pks_report_one_error(self):
        field = self._field()
        missing = max(self.pks) + 1000
        with pytest.raises(serializers.ValidationError) as exc_info:
            field.run_validation([missing, self.pks[0], missing])
        assert exc_info.value.get_codes() == ['does_not_exist']

    def test_per_item_fallback_reports_first_error(self):
        field = self._field()
        missing = max(self.pks) + 1000
        with patch.object(
            type(ManyToManyTarget.objects.all()), 'in_bulk', side_effect=TypeError,
        ):
            with self.assertNumQueries(1):
                with pytest.raises(serializers.ValidationError) as exc_info:
                    field.run_validation(iter([missing, self.pks[0], 'not-a-pk']))
        assert exc_info.value.get_codes() == ['does_not_exist']

    def test_sliced_queryset_materializes_once(self):
        # Real sliced queryset: in_bulk raises; materialize the slice once.
        allowed = list(ManyToManyTarget.objects.filter(
            pk__in=self.pks).order_by('pk')[:3])
        allowed_pks = [obj.pk for obj in allowed]
        outside = [pk for pk in self.pks if pk not in allowed_pks][0]
        field = self._field(
            ManyToManyTarget.objects.filter(pk__in=self.pks).order_by('pk')[:3]
        )
        with self.assertNumQueries(1):
            result = field.run_validation(allowed_pks)
        assert [obj.pk for obj in result] == allowed_pks
        with pytest.raises(serializers.ValidationError) as exc_info:
            field.run_validation([allowed_pks[0], outside, 'not-a-pk'])
        assert exc_info.value.get_codes() == ['does_not_exist']

    def test_in_bulk_key_miss_recovers_via_probe(self):
        # Simulate Python key miss after in_bulk (CI collation / prep): empty
        # map forces the filter probe + get recovery path.
        field = self._field()
        missing = max(self.pks) + 1000
        with patch.object(
            type(ManyToManyTarget.objects.all()),
            'in_bulk',
            return_value={},
        ):
            result = field.run_validation([self.pks[0]])
            assert [obj.pk for obj in result] == [self.pks[0]]
            with pytest.raises(serializers.ValidationError) as exc_info:
                field.run_validation([self.pks[0], missing])
        assert exc_info.value.get_codes() == ['does_not_exist']

    def test_pk_field_validation_error_is_preserved(self):
        field = serializers.PrimaryKeyRelatedField(
            queryset=ManyToManyTarget.objects.all(), many=True,
            pk_field=serializers.IntegerField())
        field.bind('targets', serializers.Serializer())
        with self.assertNumQueries(1):
            with pytest.raises(serializers.ValidationError) as exc_info:
                field.run_validation([self.pks[0], 'not-a-number'])
        assert exc_info.value.get_codes() == ['invalid']


@pytest.mark.usefixtures("reset_sequences")
class PKForeignKeyTests(TestCase):
    def setUp(self):
        target = ForeignKeyTarget(name='target-1')
        target.save()
        new_target = ForeignKeyTarget(name='target-2')
        new_target.save()
        for idx in range(1, 4):
            source = ForeignKeySource(name='source-%d' % idx, target=target)
            source.save()

    def test_foreign_key_retrieve(self):
        queryset = ForeignKeySource.objects.order_by('pk')
        serializer = ForeignKeySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'target': 1},
            {'id': 2, 'name': 'source-2', 'target': 1},
            {'id': 3, 'name': 'source-3', 'target': 1}
        ]
        with self.assertNumQueries(1):
            assert serializer.data == expected

    def test_reverse_foreign_key_retrieve(self):
        queryset = ForeignKeyTarget.objects.order_by('pk')
        serializer = ForeignKeyTargetSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'target-1', 'sources': [1, 2, 3]},
            {'id': 2, 'name': 'target-2', 'sources': []},
        ]
        with self.assertNumQueries(3):
            assert serializer.data == expected

    def test_reverse_foreign_key_retrieve_prefetch_related(self):
        queryset = ForeignKeyTarget.objects.all().prefetch_related('sources')
        serializer = ForeignKeyTargetSerializer(queryset, many=True)
        with self.assertNumQueries(2):
            serializer.data

    def test_foreign_key_update(self):
        data = {'id': 1, 'name': 'source-1', 'target': 2}
        instance = ForeignKeySource.objects.get(pk=1)
        serializer = ForeignKeySourceSerializer(instance, data=data)
        assert serializer.is_valid()
        serializer.save()
        assert serializer.data == data

        # Ensure source 1 is updated, and everything else is as expected
        queryset = ForeignKeySource.objects.order_by('pk')
        serializer = ForeignKeySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'target': 2},
            {'id': 2, 'name': 'source-2', 'target': 1},
            {'id': 3, 'name': 'source-3', 'target': 1}
        ]
        assert serializer.data == expected

    def test_foreign_key_update_incorrect_type(self):
        data = {'id': 1, 'name': 'source-1', 'target': 'foo'}
        instance = ForeignKeySource.objects.get(pk=1)
        serializer = ForeignKeySourceSerializer(instance, data=data)
        assert not serializer.is_valid()
        assert serializer.errors == {'target': ['Incorrect type. Expected pk value, received str.']}

    def test_foreign_key_with_overflowing_pk(self):
        for value in (float('inf'), float('-inf')):
            data = {'id': 1, 'name': 'source-1', 'target': value}
            instance = ForeignKeySource.objects.get(pk=1)
            serializer = ForeignKeySourceSerializer(instance, data=data)
            assert not serializer.is_valid()
            assert serializer.errors == {'target': [f'Invalid pk "{value}" - object does not exist.']}

    def test_reverse_foreign_key_update(self):
        data = {'id': 2, 'name': 'target-2', 'sources': [1, 3]}
        instance = ForeignKeyTarget.objects.get(pk=2)
        serializer = ForeignKeyTargetSerializer(instance, data=data)
        assert serializer.is_valid()
        # We shouldn't have saved anything to the db yet since save
        # hasn't been called.
        queryset = ForeignKeyTarget.objects.order_by('pk')
        new_serializer = ForeignKeyTargetSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'target-1', 'sources': [1, 2, 3]},
            {'id': 2, 'name': 'target-2', 'sources': []},
        ]
        assert new_serializer.data == expected

        serializer.save()
        assert serializer.data == data

        # Ensure target 2 is update, and everything else is as expected
        queryset = ForeignKeyTarget.objects.order_by('pk')
        serializer = ForeignKeyTargetSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'target-1', 'sources': [2]},
            {'id': 2, 'name': 'target-2', 'sources': [1, 3]},
        ]
        assert serializer.data == expected

    def test_foreign_key_create(self):
        data = {'id': 4, 'name': 'source-4', 'target': 2}
        serializer = ForeignKeySourceSerializer(data=data)
        assert serializer.is_valid()
        obj = serializer.save()
        assert serializer.data == data
        assert obj.name == 'source-4'

        # Ensure source 4 is added, and everything else is as expected
        queryset = ForeignKeySource.objects.order_by('pk')
        serializer = ForeignKeySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'target': 1},
            {'id': 2, 'name': 'source-2', 'target': 1},
            {'id': 3, 'name': 'source-3', 'target': 1},
            {'id': 4, 'name': 'source-4', 'target': 2},
        ]
        assert serializer.data == expected

    def test_reverse_foreign_key_create(self):
        data = {'id': 3, 'name': 'target-3', 'sources': [1, 3]}
        serializer = ForeignKeyTargetSerializer(data=data)
        assert serializer.is_valid()
        obj = serializer.save()
        assert serializer.data == data
        assert obj.name == 'target-3'

        # Ensure target 3 is added, and everything else is as expected
        queryset = ForeignKeyTarget.objects.order_by('pk')
        serializer = ForeignKeyTargetSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'target-1', 'sources': [2]},
            {'id': 2, 'name': 'target-2', 'sources': []},
            {'id': 3, 'name': 'target-3', 'sources': [1, 3]},
        ]
        assert serializer.data == expected

    def test_foreign_key_update_with_invalid_null(self):
        data = {'id': 1, 'name': 'source-1', 'target': None}
        instance = ForeignKeySource.objects.get(pk=1)
        serializer = ForeignKeySourceSerializer(instance, data=data)
        assert not serializer.is_valid()
        assert serializer.errors == {'target': ['This field may not be null.']}

    def test_foreign_key_with_unsaved(self):
        source = ForeignKeySource(name='source-unsaved')
        expected = {'id': None, 'name': 'source-unsaved', 'target': None}

        serializer = ForeignKeySourceSerializer(source)

        # no query if source hasn't been created yet
        with self.assertNumQueries(0):
            assert serializer.data == expected

    def test_foreign_key_with_empty(self):
        """
        Regression test for #1072

        https://github.com/encode/django-rest-framework/issues/1072
        """
        serializer = NullableForeignKeySourceSerializer()
        assert serializer.data['target'] is None

    def test_foreign_key_not_required(self):
        """
        Let's say we wanted to fill the non-nullable model field inside
        Model.save(), we would make it empty and not required.
        """
        class ModelSerializer(ForeignKeySourceSerializer):
            class Meta(ForeignKeySourceSerializer.Meta):
                extra_kwargs = {'target': {'required': False}}
        serializer = ModelSerializer(data={'name': 'test'})
        serializer.is_valid(raise_exception=True)
        assert 'target' not in serializer.validated_data

    def test_queryset_size_without_limited_choices(self):
        limited_target = ForeignKeyTarget(name="limited-target")
        limited_target.save()
        queryset = ForeignKeySourceSerializer().fields["target"].get_queryset()
        assert len(queryset) == 3

    def test_queryset_size_with_limited_choices(self):
        limited_target = ForeignKeyTarget(name="limited-target")
        limited_target.save()
        queryset = ForeignKeySourceWithLimitedChoicesSerializer().fields["target"].get_queryset()
        assert len(queryset) == 1

    def test_queryset_size_with_Q_limited_choices(self):
        limited_target = ForeignKeyTarget(name="limited-target")
        limited_target.save()

        class QLimitedChoicesSerializer(serializers.ModelSerializer):
            class Meta:
                model = ForeignKeySourceWithQLimitedChoices
                fields = ("id", "target")

        queryset = QLimitedChoicesSerializer().fields["target"].get_queryset()
        assert len(queryset) == 1


@pytest.mark.usefixtures("reset_sequences")
class PKRelationTests(TestCase):

    def setUp(self):
        self.target = ForeignKeyTarget.objects.create(name='target-1')
        ForeignKeySource.objects.create(name='source-1', target=self.target)
        ForeignKeySource.objects.create(name='source-2', target=self.target)

    def test_relation_field_callable_source(self):
        serializer = ForeignKeyTargetCallableSourceSerializer(self.target)
        expected = {
            'id': 1,
            'name': 'target-1',
            'first_source': 1,
        }
        with self.assertNumQueries(1):
            self.assertEqual(serializer.data, expected)

    def test_relation_field_property_source(self):
        serializer = ForeignKeyTargetPropertySourceSerializer(self.target)
        expected = {
            'id': 1,
            'name': 'target-1',
            'first_source': 1,
        }
        with self.assertNumQueries(1):
            self.assertEqual(serializer.data, expected)


@pytest.mark.usefixtures("reset_sequences")
class PKNullableForeignKeyTests(TestCase):
    def setUp(self):
        target = ForeignKeyTarget(name='target-1')
        target.save()
        for idx in range(1, 4):
            if idx == 3:
                target = None
            source = NullableForeignKeySource(name='source-%d' % idx, target=target)
            source.save()

    def test_foreign_key_retrieve_with_null(self):
        queryset = NullableForeignKeySource.objects.order_by('pk')
        serializer = NullableForeignKeySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'target': 1},
            {'id': 2, 'name': 'source-2', 'target': 1},
            {'id': 3, 'name': 'source-3', 'target': None},
        ]
        assert serializer.data == expected

    def test_foreign_key_create_with_valid_null(self):
        data = {'id': 4, 'name': 'source-4', 'target': None}
        serializer = NullableForeignKeySourceSerializer(data=data)
        assert serializer.is_valid()
        obj = serializer.save()
        assert serializer.data == data
        assert obj.name == 'source-4'

        # Ensure source 4 is created, and everything else is as expected
        queryset = NullableForeignKeySource.objects.order_by('pk')
        serializer = NullableForeignKeySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'target': 1},
            {'id': 2, 'name': 'source-2', 'target': 1},
            {'id': 3, 'name': 'source-3', 'target': None},
            {'id': 4, 'name': 'source-4', 'target': None}
        ]
        assert serializer.data == expected

    def test_foreign_key_create_with_valid_emptystring(self):
        """
        The emptystring should be interpreted as null in the context
        of relationships.
        """
        data = {'id': 4, 'name': 'source-4', 'target': ''}
        expected_data = {'id': 4, 'name': 'source-4', 'target': None}
        serializer = NullableForeignKeySourceSerializer(data=data)
        assert serializer.is_valid()
        obj = serializer.save()
        assert serializer.data == expected_data
        assert obj.name == 'source-4'

        # Ensure source 4 is created, and everything else is as expected
        queryset = NullableForeignKeySource.objects.order_by('pk')
        serializer = NullableForeignKeySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'target': 1},
            {'id': 2, 'name': 'source-2', 'target': 1},
            {'id': 3, 'name': 'source-3', 'target': None},
            {'id': 4, 'name': 'source-4', 'target': None}
        ]
        assert serializer.data == expected

    def test_foreign_key_update_with_valid_null(self):
        data = {'id': 1, 'name': 'source-1', 'target': None}
        instance = NullableForeignKeySource.objects.get(pk=1)
        serializer = NullableForeignKeySourceSerializer(instance, data=data)
        assert serializer.is_valid()
        serializer.save()
        assert serializer.data == data

        # Ensure source 1 is updated, and everything else is as expected
        queryset = NullableForeignKeySource.objects.order_by('pk')
        serializer = NullableForeignKeySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'target': None},
            {'id': 2, 'name': 'source-2', 'target': 1},
            {'id': 3, 'name': 'source-3', 'target': None}
        ]
        assert serializer.data == expected

    def test_foreign_key_update_with_valid_emptystring(self):
        """
        The emptystring should be interpreted as null in the context
        of relationships.
        """
        data = {'id': 1, 'name': 'source-1', 'target': ''}
        expected_data = {'id': 1, 'name': 'source-1', 'target': None}
        instance = NullableForeignKeySource.objects.get(pk=1)
        serializer = NullableForeignKeySourceSerializer(instance, data=data)
        assert serializer.is_valid()
        serializer.save()
        assert serializer.data == expected_data

        # Ensure source 1 is updated, and everything else is as expected
        queryset = NullableForeignKeySource.objects.order_by('pk')
        serializer = NullableForeignKeySourceSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'source-1', 'target': None},
            {'id': 2, 'name': 'source-2', 'target': 1},
            {'id': 3, 'name': 'source-3', 'target': None}
        ]
        assert serializer.data == expected

    def test_null_uuid_foreign_key_serializes_as_none(self):
        source = NullableUUIDForeignKeySource(name='Source')
        serializer = NullableUUIDForeignKeySourceSerializer(source)
        data = serializer.data
        assert data["target"] is None

    def test_nullable_uuid_foreign_key_is_valid_when_none(self):
        data = {"name": "Source", "target": None}
        serializer = NullableUUIDForeignKeySourceSerializer(data=data)
        assert serializer.is_valid(), serializer.errors


@pytest.mark.usefixtures("reset_sequences")
class PKNullableOneToOneTests(TestCase):
    def setUp(self):
        target = OneToOneTarget(name='target-1')
        target.save()
        new_target = OneToOneTarget(name='target-2')
        new_target.save()
        source = NullableOneToOneSource(name='source-1', target=new_target)
        source.save()

    def test_reverse_foreign_key_retrieve_with_null(self):
        queryset = OneToOneTarget.objects.order_by('pk')
        serializer = NullableOneToOneTargetSerializer(queryset, many=True)
        expected = [
            {'id': 1, 'name': 'target-1', 'nullable_source': None},
            {'id': 2, 'name': 'target-2', 'nullable_source': 1},
        ]
        assert serializer.data == expected


class OneToOnePrimaryKeyTests(TestCase):

    def setUp(self):
        # Given: Some target models already exist
        self.target = target = OneToOneTarget(name='target-1')
        target.save()
        self.alt_target = alt_target = OneToOneTarget(name='target-2')
        alt_target.save()

    def test_one_to_one_when_primary_key(self):
        # When: Creating a Source pointing at the id of the second Target
        target_pk = self.alt_target.id
        source = OneToOnePKSourceSerializer(data={'name': 'source-2', 'target': target_pk})
        # Then: The source is valid with the serializer
        if not source.is_valid():
            self.fail(f"Expected OneToOnePKTargetSerializer to be valid but had errors: {source.errors}")
        # Then: Saving the serializer creates a new object
        new_source = source.save()
        # Then: The new object has the same pk as the target object
        self.assertEqual(new_source.pk, target_pk)

    def test_one_to_one_when_primary_key_no_duplicates(self):
        # When: Creating a Source pointing at the id of the second Target
        target_pk = self.target.id
        data = {'name': 'source-1', 'target': target_pk}
        source = OneToOnePKSourceSerializer(data=data)
        # Then: The source is valid with the serializer
        self.assertTrue(source.is_valid())
        # Then: Saving the serializer creates a new object
        new_source = source.save()
        # Then: The new object has the same pk as the target object
        self.assertEqual(new_source.pk, target_pk)
        # When: Trying to create a second object
        second_source = OneToOnePKSourceSerializer(data=data)
        self.assertFalse(second_source.is_valid())
        expected = {'target': ['one to one pk source with this target already exists.']}
        self.assertDictEqual(second_source.errors, expected)

    def test_one_to_one_when_primary_key_does_not_exist(self):
        # Given: a target PK that does not exist
        target_pk = self.target.pk + self.alt_target.pk
        source = OneToOnePKSourceSerializer(data={'name': 'source-2', 'target': target_pk})
        # Then: The source is not valid with the serializer
        self.assertFalse(source.is_valid())
        self.assertIn("Invalid pk", source.errors['target'][0])
        self.assertIn("object does not exist", source.errors['target'][0])


class ManyRelatedFieldDictInputTests(TestCase):
    def test_dict_input_is_invalid(self):
        # A mapping must not be silently treated as a list of its keys,
        # matching the behavior of `ListField`.
        target = ManyToManyTarget.objects.create(name='target-1')
        field = serializers.PrimaryKeyRelatedField(
            queryset=ManyToManyTarget.objects.all(), many=True
        )
        with pytest.raises(serializers.ValidationError) as exc_info:
            field.run_validation({str(target.pk): 'target-1'})
        assert exc_info.value.detail == [
            'Expected a list of items but got type "dict".'
        ]
