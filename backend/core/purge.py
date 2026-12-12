from django.db import transaction

def _children(model):
 for f in model._meta.get_fields(include_hidden=True):
  if f.auto_created and not f.concrete and (f.one_to_many or f.one_to_one):yield f

def purge_qs(qs,seen=None):
 seen=set() if seen is None else seen
 model=qs.model
 pks=[p for p in qs.values_list('pk',flat=True) if (model,p) not in seen]
 if not pks:return
 seen.update((model,p) for p in pks)
 for rel in _children(model):
  purge_qs(rel.related_model._default_manager.filter(**{rel.field.name+'__in':pks}),seen)
 model._default_manager.filter(pk__in=pks).delete()

@transaction.atomic
def purge(obj):
 purge_qs(type(obj)._default_manager.filter(pk=obj.pk))
