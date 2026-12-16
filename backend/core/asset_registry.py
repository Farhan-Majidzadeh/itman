from django.db import transaction
from django.db.models import Sum, Count
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.response import Response
from .models import (
    Asset, AssetMovement, Supplier, ServiceProvider, OrganizationUnit, Employee,
    EmployeeUnitAssignment, AuditLog
)
from .security import require_company_permission, has_any_permission, permission_filter
from .views import ScopedViewSet


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ['id','company','name','contact_name','phone','email','address','notes','active']
        read_only_fields = ['id','company']


class ServiceProviderSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceProvider
        fields = ['id','company','name','contact_name','phone','email','address','services','notes','active']
        read_only_fields = ['id','company']


class OrganizationUnitSerializer(serializers.ModelSerializer):
    parent_name = serializers.CharField(source='parent.name',read_only=True,default='')
    branch_name = serializers.CharField(source='branch.name',read_only=True,default='کل سازمان')
    class Meta:
        model = OrganizationUnit
        fields = ['id','company','branch','branch_name','parent','parent_name','name','code','active']
        read_only_fields = ['id','company']
    def validate(self,data):
        company=self.context['request'].query_params.get('company')
        branch=data.get('branch',getattr(self.instance,'branch',None))
        parent=data.get('parent',getattr(self.instance,'parent',None))
        if branch and str(branch.company_id)!=company:raise serializers.ValidationError({'branch':'شعبه متعلق به شرکت انتخاب‌شده نیست'})
        if parent and str(parent.company_id)!=company:raise serializers.ValidationError({'parent':'واحد والد متعلق به شرکت انتخاب‌شده نیست'})
        node=parent
        while node:
            if self.instance and node.pk==self.instance.pk:raise serializers.ValidationError({'parent':'واحد نمی‌تواند زیرمجموعهٔ خودش باشد'})
            node=node.parent
        return data


class EmployeeSerializer(serializers.ModelSerializer):
    branch_name = serializers.CharField(source='branch.name',read_only=True,default='کل سازمان')
    current_unit = serializers.SerializerMethodField()
    class Meta:
        model = Employee
        fields = ['id','company','branch','branch_name','employee_no','full_name','national_id','email','phone','hire_date','active','notes','current_unit']
    def get_current_unit(self,obj):
        assignment=next((x for x in obj.unit_assignments.all() if x.end_date is None),None)
        return assignment.unit.name if assignment else ''
        read_only_fields = ['id','company']
    def validate_branch(self,value):
        if value and str(value.company_id)!=self.context['request'].query_params.get('company'):
            raise serializers.ValidationError('شعبه متعلق به شرکت انتخاب‌شده نیست')
        return value


class EmployeeUnitAssignmentSerializer(serializers.ModelSerializer):
    employee_name = serializers.CharField(source='employee.full_name',read_only=True)
    unit_name = serializers.CharField(source='unit.name',read_only=True)
    class Meta:
        model = EmployeeUnitAssignment
        fields = ['id','company','branch','employee','employee_name','unit','unit_name','title','start_date','end_date']
        read_only_fields = ['id','company']
    def validate(self,data):
        company=self.context['request'].query_params.get('company')
        employee=data.get('employee',getattr(self.instance,'employee',None))
        unit=data.get('unit',getattr(self.instance,'unit',None))
        if employee and str(employee.company_id)!=company:raise serializers.ValidationError({'employee':'کارمند متعلق به شرکت انتخاب‌شده نیست'})
        if unit and str(unit.company_id)!=company:raise serializers.ValidationError({'unit':'واحد متعلق به شرکت انتخاب‌شده نیست'})
        if employee and unit and employee.branch_id and unit.branch_id and employee.branch_id!=unit.branch_id:
            raise serializers.ValidationError({'unit':'شعبهٔ کارمند و واحد یکسان نیست'})
        start_date=data.get('start_date',getattr(self.instance,'start_date',None))
        end_date=data.get('end_date',getattr(self.instance,'end_date',None))
        if employee and start_date:
            from django.db.models import Q
            overlapping=EmployeeUnitAssignment.objects.filter(employee=employee).filter(Q(end_date__isnull=True)|Q(end_date__gte=start_date))
            if end_date:overlapping=overlapping.filter(start_date__lte=end_date)
            if self.instance:overlapping=overlapping.exclude(pk=self.instance.pk)
            if overlapping.exists():raise serializers.ValidationError({'start_date':'بازهٔ تخصیص با یک تخصیص دیگر هم‌پوشانی دارد'})
        if employee and end_date and employee.assets.filter(is_consumable=False,assigned_employee=employee).exists():
            raise serializers.ValidationError({'end_date':'ابتدا دارایی‌های غیرمصرفی را از کارمند تحویل بگیرید؛ سپس پایان فعالیت را ثبت کنید'})
        return data


class AssetMovementSerializer(serializers.ModelSerializer):
    asset_name=serializers.CharField(source='asset.name',read_only=True)
    employee_name=serializers.CharField(source='employee.full_name',read_only=True,default='')
    service_provider_name=serializers.CharField(source='service_provider.name',read_only=True,default='')
    movement_label=serializers.CharField(source='get_movement_type_display',read_only=True)
    class Meta:
        model=AssetMovement
        fields=['id','company','branch','asset','asset_name','movement_type','movement_label','employee','employee_name','service_provider','service_provider_name','moved_at','expected_return','cost','notes','performed_by']
        read_only_fields=['id','company','branch','performed_by']
    def validate(self,data):
        company=self.context['request'].query_params.get('company')
        asset=data.get('asset')
        employee=data.get('employee')
        provider=data.get('service_provider')
        if asset and str(asset.company_id)!=company:raise serializers.ValidationError({'asset':'دارایی متعلق به شرکت انتخاب‌شده نیست'})
        if employee and str(employee.company_id)!=company:raise serializers.ValidationError({'employee':'کارمند متعلق به شرکت انتخاب‌شده نیست'})
        if provider and str(provider.company_id)!=company:raise serializers.ValidationError({'service_provider':'سرویس‌دهنده متعلق به شرکت انتخاب‌شده نیست'})
        typ=data.get('movement_type')
        if typ=='return_employee' and asset and asset.is_consumable:raise serializers.ValidationError({'movement_type':'برای کالای مصرفی تحویل‌گیری لازم نیست'})
        return data


class CompanyRecordViewSet(viewsets.ModelViewSet):
    module='assets'
    def company_id(self):
        return self.request.query_params.get('company')
    def get_queryset(self):
        cid=self.company_id()
        if not cid:raise ValidationError({'company':'شرکت را انتخاب کنید'})
        if not has_any_permission(self.request.user,cid,self.module,'view'):raise PermissionDenied('مجوز مشاهده لازم است')
        return self.queryset.filter(company_id=cid).order_by('name','pk')
    def perform_create(self,serializer):
        cid=self.company_id()
        require_company_permission(self.request.user,cid,self.module,'create')
        serializer.save(company_id=cid)
    def perform_update(self,serializer):
        require_company_permission(self.request.user,serializer.instance.company_id,self.module,'edit')
        serializer.save()
    def perform_destroy(self,instance):
        require_company_permission(self.request.user,instance.company_id,self.module,'delete')
        instance.delete()


class SupplierViewSet(CompanyRecordViewSet):
    queryset=Supplier.objects.all();serializer_class=SupplierSerializer


class ServiceProviderViewSet(CompanyRecordViewSet):
    queryset=ServiceProvider.objects.all();serializer_class=ServiceProviderSerializer


class OrganizationUnitViewSet(ScopedViewSet):
    queryset=OrganizationUnit.objects.select_related('parent','branch').all()
    serializer_class=OrganizationUnitSerializer;module='users'


class EmployeeViewSet(ScopedViewSet):
    queryset=Employee.objects.select_related('branch').prefetch_related('unit_assignments__unit').all();serializer_class=EmployeeSerializer;module='users'


class EmployeeUnitAssignmentViewSet(ScopedViewSet):
    queryset=EmployeeUnitAssignment.objects.select_related('employee','unit').all()
    serializer_class=EmployeeUnitAssignmentSerializer;module='users'
    def perform_create(self,serializer):
        cid=self.company_id();unit=serializer.validated_data['unit']
        require_company_permission(self.request.user,cid,'users','create',unit.branch_id)
        serializer.save(company_id=cid,branch=unit.branch)
    def perform_update(self,serializer):
        instance=serializer.instance;unit=serializer.validated_data.get('unit',instance.unit)
        require_company_permission(self.request.user,instance.company_id,'users','edit',instance.branch_id)
        if 'unit' in serializer.validated_data:require_company_permission(self.request.user,instance.company_id,'users','edit',unit.branch_id)
        serializer.save(branch=unit.branch)


class AssetMovementViewSet(viewsets.ModelViewSet):
    queryset=AssetMovement.objects.select_related('asset','employee','service_provider').all()
    serializer_class=AssetMovementSerializer
    def company_id(self):
        cid=self.request.query_params.get('company')
        if not cid:raise ValidationError({'company':'شرکت را انتخاب کنید'})
        return cid
    def get_queryset(self):
        cid=self.company_id()
        if not has_any_permission(self.request.user,cid,'assets','view'):raise PermissionDenied('مجوز مشاهده دارایی لازم است')
        return self.queryset.filter(company_id=cid).filter(permission_filter(self.request.user,cid,'assets','view')).order_by('-moved_at','-pk')
    @transaction.atomic
    def perform_create(self,serializer):
        cid=self.company_id()
        data=serializer.validated_data
        asset=data['asset']
        require_company_permission(self.request.user,cid,'assets','create',asset.branch_id)
        kind=data['movement_type']
        if kind=='issue_employee':
            if not data['employee'].active:raise ValidationError({'employee':'کارمند غیرفعال است'})
            if asset.status in ('maintenance','retired','consumed'):raise ValidationError({'asset':'وضعیت فعلی دارایی اجازهٔ تحویل نمی‌دهد'})
            if asset.assigned_employee_id:
                raise ValidationError({'asset':'ابتدا دارایی ثبت‌شده نزد کارمند را تحویل بگیرید'})
        elif kind=='return_employee':
            if asset.assigned_employee_id!=data['employee'].pk:raise ValidationError({'asset':'دارایی نزد این کارمند ثبت نشده است'})
        elif kind=='send_service':
            if asset.assigned_employee_id:raise ValidationError({'asset':'ابتدا دارایی را از کارمند تحویل بگیرید'})
            if asset.status in ('maintenance','retired','consumed'):raise ValidationError({'asset':'وضعیت فعلی دارایی اجازهٔ ارسال برای تعمیر نمی‌دهد'})
        elif kind=='receive_service':
            if asset.status!='maintenance' or asset.service_provider_id!=data['service_provider'].pk:
                raise ValidationError({'asset':'دارایی نزد این سرویس‌دهنده برای تعمیر ثبت نشده است'})
        obj=serializer.save(company_id=cid,branch_id=asset.branch_id,performed_by=self.request.user)
        if kind=='issue_employee':
            asset.assigned_employee=data['employee']
            if asset.is_consumable:asset.status='consumed'
            asset.save(update_fields=['assigned_employee','status'])
        elif kind=='return_employee':
            asset.assigned_employee=None
            asset.save(update_fields=['assigned_employee'])
        elif kind=='send_service':
            asset.service_provider=data['service_provider'];asset.status='maintenance'
            asset.save(update_fields=['service_provider','status'])
        elif kind=='receive_service':
            asset.service_provider=None;asset.status='active'
            asset.save(update_fields=['service_provider','status'])
        AuditLog.objects.create(company_id=cid,branch_id=asset.branch_id,actor=self.request.user,module='assets',action=kind,object_id=str(asset.pk),detail=obj.get_movement_type_display())
    def perform_update(self,serializer):
        raise PermissionDenied('گردش ثبت‌شده قابل ویرایش نیست؛ گردش اصلاحی جدید ثبت کنید')
    def perform_destroy(self,instance):
        raise PermissionDenied('گردش دارایی حذف‌پذیر نیست')


@api_view(['GET'])
def asset_performance_report(request):
    cid=request.query_params.get('company')
    if not cid:raise ValidationError({'company':'شرکت را انتخاب کنید'})
    if not has_any_permission(request.user,cid,'reports','view'):raise PermissionDenied('مجوز گزارش لازم است')
    asset_scope=permission_filter(request.user,cid,'reports','view')
    assets=list(Asset.objects.filter(company_id=cid).filter(asset_scope).select_related('supplier'))
    movements=list(AssetMovement.objects.filter(company_id=cid).filter(asset_scope).order_by('moved_at'))
    by_asset={}
    for movement in movements:
        by_asset.setdefault(movement.asset_id,[]).append(movement)
    groups={}
    today=timezone.localdate()
    for asset in assets:
        key=(asset.kind,asset.brand or 'بدون برند',asset.supplier.name if asset.supplier_id else 'بدون تأمین‌کننده',asset.warranty_until.isoformat() if asset.warranty_until else 'نامشخص')
        group=groups.setdefault(key,{'kind':asset.kind,'brand':asset.brand or 'بدون برند','supplier':key[2],'warranty_until':key[3],'asset_count':0,'active_count':0,'under_warranty_count':0,'repair_count':0,'repair_cost':0.0,'downtime_days':0})
        group['asset_count']+=1
        if asset.status=='active':group['active_count']+=1
        if asset.warranty_until and asset.warranty_until>=today:group['under_warranty_count']+=1
        opened=None
        for movement in by_asset.get(asset.pk,[]):
            if movement.movement_type in ('send_service','receive_service'):
                group['repair_cost']+=float(movement.cost or 0)
            if movement.movement_type=='send_service':
                group['repair_count']+=1;opened=movement.moved_at
            elif movement.movement_type=='receive_service' and opened:
                group['downtime_days']+=(movement.moved_at-opened).days
                opened=None
        if opened:group['downtime_days']+=(timezone.now()-opened).days
    return Response({'results':sorted(groups.values(),key=lambda x:(x['kind'],x['brand'],x['supplier']))})
