from fastapi import FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional
from datetime import date
from enum import Enum

app = FastAPI(title="API Quản lý Tiến độ Giao hàng Logistics")

class CarrierStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"

class ShiftEnum(str, Enum):
    MORNING = "MORNING"
    AFTERNOON = "AFTERNOON"
    NIGHT = "NIGHT"

class Carrier(BaseModel):
    id: int
    code: str
    name: str
    max_weight_capacity: int
    status: CarrierStatus

class CarrierCreate(BaseModel):
    code: str = Field(..., description="Mã đối tác duy nhất")
    name: str = Field(..., min_length=3, description="Tên đối tác tối thiểu 3 ký tự")
    max_weight_capacity: int = Field(..., gt=0, description="Tải trọng phải lớn hơn 0")
    status: CarrierStatus = Field(default=CarrierStatus.ACTIVE)

class CarrierUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=3)
    max_weight_capacity: Optional[int] = Field(None, gt=0)
    status: Optional[CarrierStatus] = None

class Shipment(BaseModel):
    id: int
    carrier_id: int
    order_reference: str
    total_weight: int
    dispatch_date: str  #  dạng YYYY-MM-DD
    shift: ShiftEnum

class ShipmentCreate(BaseModel):
    carrier_id: int
    order_reference: str = Field(..., min_length=1)
    total_weight: int = Field(..., gt=0, description="Khối lượng phải lớn hơn 0")
    dispatch_date: str = Field(..., description="Định dạng YYYY-MM-DD")
    shift: ShiftEnum

carriers_db: List[Carrier] = [
    Carrier(id=1, code="GHN", name="Giao Hang Nhanh", max_weight_capacity=5000, status=CarrierStatus.ACTIVE),
    Carrier(id=2, code="GHTK", name="Giao Hang Tiet Kiem", max_weight_capacity=3000, status=CarrierStatus.ACTIVE),
    Carrier(id=3, code="VTP", name="Viettel Post", max_weight_capacity=10000, status=CarrierStatus.SUSPENDED)
]

shipments_db: List[Shipment] = [
    Shipment(id=1, carrier_id=1, order_reference="ORD-2026-001", total_weight=4200, dispatch_date="2026-07-01", shift=ShiftEnum.MORNING)
]

# Biến đếm tăng tự động cho ID
carrier_id_counter = 4
shipment_id_counter = 2


@app.post("/carriers", response_model=Carrier, status_code=status.HTTP_201_CREATED)
def create_carrier(carrier_in: CarrierCreate):
    global carrier_id_counter
    
    # Kiểm tra trùng code (Unique)
    for c in carriers_db:
        if c.code.upper() == carrier_in.code.upper():
            raise HTTPException(status_code=400, detail=f"Carrier code '{carrier_in.code}' already exists.")
            
    new_carrier = Carrier(
        id=carrier_id_counter,
        code=carrier_in.code,
        name=carrier_in.name,
        max_weight_capacity=carrier_in.max_weight_capacity,
        status=carrier_in.status
    )
    carriers_db.append(new_carrier)
    carrier_id_counter += 1
    return new_carrier

@app.get("/carriers", response_model=List[Carrier])
def get_carriers(
    keyword: Optional[str] = Query(None, description="Tìm theo code hoặc name (không phân biệt hoa thường)"),
    status: Optional[CarrierStatus] = Query(None, description="Lọc theo trạng thái"),
    min_weight: Optional[int] = Query(None, description="Lọc tải trọng tối thiểu", gt=0)
):
    results = carriers_db
    
    # Lọc theo keyword (code hoặc name)
    if keyword:
        kw = keyword.lower()
        results = [c for c in results if kw in c.code.lower() or kw in c.name.lower()]
        
    # Lọc theo status chính xác
    if status:
        results = [c for c in results if c.status == status]
        
    # Lọc theo tải trọng tối thiểu
    if min_weight is not None:
        results = [c for c in results if c.max_weight_capacity >= min_weight]
        
    return results

@app.get("/carriers/{carrier_id}", response_model=Carrier)
def get_carrier_detail(carrier_id: int):
    for c in carriers_db:
        if c.id == carrier_id:
            return c
    raise HTTPException(status_code=404, detail="Carrier not found")

@app.put("/carriers/{carrier_id}", response_model=Carrier)
def update_carrier(carrier_id: int, carrier_in: CarrierUpdate):
    for c in carriers_db:
        if c.id == carrier_id:
            if carrier_in.name is not None:
                c.name = carrier_in.name
            if carrier_in.max_weight_capacity is not None:
                c.max_weight_capacity = carrier_in.max_weight_capacity
            if carrier_in.status is not None:
                c.status = carrier_in.status
            return c
    raise HTTPException(status_code=404, detail="Carrier not found")

@app.delete("/carriers/{carrier_id}", status_code=status.HTTP_200_OK)
def delete_carrier(carrier_id: int):
    for idx, c in enumerate(carriers_db):
        if c.id == carrier_id:
            carriers_db.pop(idx)
            return {"message": f"Carrier {carrier_id} deleted successfully"}
    raise HTTPException(status_code=404, detail="Carrier not found")

@app.post("/shipments", response_model=Shipment, status_code=status.HTTP_201_CREATED)
def create_shipment(shipment_in: ShipmentCreate):
    global shipment_id_counter
    
    target_carrier = None
    for c in carriers_db:
        if c.id == shipment_in.carrier_id:
            target_carrier = c
            break
            
    if not target_carrier:
        raise HTTPException(status_code=400, detail="Carrier ID does not exist.")
        

    if target_carrier.status != CarrierStatus.ACTIVE:
        raise HTTPException(status_code=400, detail="Selected carrier is not ACTIVE.")

    if shipment_in.total_weight > target_carrier.max_weight_capacity:
        raise HTTPException(
            status_code=400, 
            detail=f"Total weight ({shipment_in.total_weight}) exceeds carrier capacity ({target_carrier.max_weight_capacity})."
        )
        
    for s in shipments_db:
        if (s.carrier_id == shipment_in.carrier_id and 
            s.dispatch_date == shipment_in.dispatch_date and 
            s.shift == shipment_in.shift):
            raise HTTPException(
                status_code=400, 
                detail="This carrier is already scheduled for another shipment on this date and shift."
            )
            
    # Tạo mới nếu thỏa mãn hết điều kiện
    new_shipment = Shipment(
        id=shipment_id_counter,
        carrier_id=shipment_in.carrier_id,
        order_reference=shipment_in.order_reference,
        total_weight=shipment_in.total_weight,
        dispatch_date=shipment_in.dispatch_date,
        shift=shipment_in.shift
    )
    shipments_db.append(new_shipment)
    shipment_id_counter += 1
    return new_shipment

@app.get("/shipments", response_model=List[Shipment])
def get_shipments():
    return shipments_db
