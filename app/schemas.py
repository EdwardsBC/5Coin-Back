from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, EmailStr, Field, model_validator


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)
    name: str | None = None
    rule: Literal["50/30/20", "70/20/10", "60/20/20"] = "50/30/20"


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class RegisterResponse(BaseModel):
    message: str
    email: str


class MessageResponse(BaseModel):
    message: str


class TokenBody(BaseModel):
    token: str


class ForgotPasswordBody(BaseModel):
    email: EmailStr


class ResetPasswordBody(BaseModel):
    token: str
    password: str = Field(min_length=1)


class ResendVerificationBody(BaseModel):
    email: EmailStr


class UserAlertsOut(BaseModel):
    paymentDaysBefore: int = 3
    salaryDaysBefore: int = 1
    budgetThreshold: int = 80
    antExpenseAlert: bool = True


class UserAlertsTestBody(BaseModel):
    """Valores vigentes desde Configuración (mismos límites que la UI)."""

    paymentDaysBefore: int = Field(3, ge=1, le=10)
    salaryDaysBefore: int = Field(1, ge=0, le=7)
    budgetThreshold: int = Field(80, ge=50, le=100)
    antExpenseAlert: bool = True


class SavingsAccountOut(BaseModel):
    id: str
    name: str
    startDate: str = ""
    amount: float = 0
    isGoal: bool = False
    goalTarget: float | None = None


class BudgetBoxOut(BaseModel):
    id: str
    name: str


class UserPreferencesOut(BaseModel):
    rule: Literal["50/30/20", "70/20/10", "60/20/20", "manual"] = "50/30/20"
    distributionLocked: bool = False
    alerts: UserAlertsOut = Field(default_factory=UserAlertsOut)
    # ISO 3166-1 alpha-2 (Latinoamérica). Solo referencia para UI / formato de moneda.
    displayCountry: str = "PE"
    favorites: list[str] = Field(default_factory=list)
    boxes: list[BudgetBoxOut] = Field(default_factory=list)
    savingsAccounts: list[SavingsAccountOut] = Field(default_factory=list)


class UserProfile(BaseModel):
    name: str
    email: str
    emailVerified: bool = True
    role: Literal["admin", "user", "premium"] = "user"
    photoUrl: str | None = None
    preferences: UserPreferencesOut

    model_config = {"from_attributes": False}


class UserPatchMe(BaseModel):
    name: str | None = None
    photoUrl: str | None = None
    preferences: dict | None = None


Bucket = str
SpendBucket = str


class TransactionBase(BaseModel):
    type: Literal["income", "expense", "transfer"]
    category: str
    amount: float = Field(gt=0)
    date: str
    description: str
    isFixed: bool = False
    isAnt: bool = False
    status: Literal["paid", "pending"] = "pending"
    bucket: Bucket = "needs"
    toBucket: Bucket | None = None


class TransactionCreate(TransactionBase):
    @model_validator(mode="after")
    def validate_buckets(self) -> TransactionCreate:
        if not isinstance(self.bucket, str) or not self.bucket.strip():
            raise ValueError("Debes indicar una caja válida")
        if self.type == "transfer":
            if self.toBucket is None or not str(self.toBucket).strip() or self.toBucket == self.bucket:
                raise ValueError("Traslado: elija una cuenta destino distinta al origen")
            return self
        return self


class TransactionOut(TransactionBase):
    id: str
    createdAt: str | None = None
    sortOrder: int | None = None

    model_config = {"from_attributes": True}


class TransactionReorderBody(BaseModel):
    direction: Literal["up", "down"] | None = None
    target_index: int | None = Field(None, ge=0, alias="targetIndex")
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)

    model_config = {"populate_by_name": True}


class TransactionStatusUpdate(BaseModel):
    status: Literal["paid", "pending"]


class TransactionUpdate(BaseModel):
    description: str | None = Field(default=None, min_length=1, max_length=512)
    category: str | None = Field(default=None, min_length=1, max_length=128)
    amount: float | None = Field(default=None, gt=0)
    date: str | None = Field(default=None, min_length=10, max_length=32)
    status: Literal["paid", "pending"] | None = None


class GoalBase(BaseModel):
    title: str
    target: float
    current: float = 0
    deadline: str = ""
    category: Literal["savings", "purchase", "emergency"] = "savings"


class GoalCreate(GoalBase):
    pass


class GoalOut(GoalBase):
    id: str

    model_config = {"from_attributes": True}


class GoalUpdate(BaseModel):
    title: str | None = None
    target: float | None = Field(default=None, gt=0)
    deadline: str | None = None
    category: Literal["savings", "purchase", "emergency"] | None = None


class GoalContribute(BaseModel):
    amount: float = Field(gt=0)


class GoalWithdraw(BaseModel):
    amount: float = Field(gt=0)
    toBucket: SpendBucket


class CategoryMetaEntry(BaseModel):
    enabled: bool = True
    color: str | None = None
    lockedName: bool = False
    bucket: Bucket | None = None


class BudgetOut(BaseModel):
    monthlyIncome: float
    categories: dict[str, float]
    categoryMeta: dict[str, CategoryMetaEntry] = Field(default_factory=dict)


class BudgetUpdate(BaseModel):
    monthlyIncome: float
    categories: dict[str, float]
    categoryMeta: dict[str, CategoryMetaEntry] = Field(default_factory=dict)


class PlannedPaymentBase(BaseModel):
    title: str
    description: str = ""
    amount: float
    cycle: str
    weeklyDays: list[int] | None = None
    dayOfMonth: int | None = None
    monthOfYear: int | None = None
    dueDate: str
    status: Literal["paid", "pending", "overdue"] = "pending"
    enabled: bool = True
    lateFee: float = 0
    lateFeeInterval: Literal["daily", "weekly", "monthly", "once"] = "once"
    category: str = "Pagos"
    bucket: SpendBucket = "needs"
    customPayDates: dict[str, int] | None = None
    autoCredit: bool = False


class PlannedPaymentCreate(PlannedPaymentBase):
    pass


class PlannedPaymentUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    amount: float | None = None
    cycle: str | None = None
    weeklyDays: list[int] | None = None
    dayOfMonth: int | None = None
    monthOfYear: int | None = None
    dueDate: str | None = None
    status: Literal["paid", "pending", "overdue"] | None = None
    enabled: bool | None = None
    lateFee: float | None = None
    lateFeeInterval: Literal["daily", "weekly", "monthly", "once"] | None = None
    category: str | None = None
    bucket: SpendBucket | None = None
    customPayDates: dict[str, int] | None = None
    autoCredit: bool | None = None


class PlannedPaymentOut(PlannedPaymentBase):
    id: str


class SalaryProfileBase(BaseModel):
    name: str
    grossAmount: float | None = None
    netAmount: float
    payCycle: str
    payDay: int | None = None
    customPayDates: dict[str, int] | None = None
    lastPayDate: str | None = None
    enabled: bool = True
    autoCredit: bool = False


class SalaryProfileCreate(SalaryProfileBase):
    pass


class SalaryProfileUpdate(BaseModel):
    name: str | None = None
    grossAmount: float | None = None
    netAmount: float | None = None
    payCycle: str | None = None
    payDay: int | None = None
    customPayDates: dict[str, int] | None = None
    lastPayDate: str | None = None
    enabled: bool | None = None
    autoCredit: bool | None = None


class SalaryProfileOut(SalaryProfileBase):
    id: str


class FinanceState(BaseModel):
    user: UserProfile
    transactions: list[TransactionOut]
    goals: list[GoalOut]
    budget: BudgetOut
    payments: list[PlannedPaymentOut] = Field(default_factory=list)
    salaries: list[SalaryProfileOut] = Field(default_factory=list)


class AdminSidebarMetricOut(BaseModel):
    path: str
    label: str
    visits: int


class AdminCountryCountOut(BaseModel):
    country: str
    total: int


class AdminDashboardOut(BaseModel):
    totalUsers: int
    verifiedUsers: int
    sidebarUsage: list[AdminSidebarMetricOut] = Field(default_factory=list)
    usersByCountry: list[AdminCountryCountOut] = Field(default_factory=list)
    availableYears: list[int] = Field(default_factory=list)


class AdminUserOut(BaseModel):
    id: int
    name: str
    email: str
    emailVerified: bool
    role: Literal["admin", "user", "premium"]
    isBanned: bool
    banPermanent: bool
    banUntil: str | None = None
    lastLoginAt: str | None = None
    country: str = "PE"


class AdminUpdateRoleBody(BaseModel):
    role: Literal["admin", "user", "premium"]


class AdminBanBody(BaseModel):
    permanent: bool = False
    minutes: int | None = Field(default=None, ge=1)


class AdminSidebarTrackBody(BaseModel):
    path: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=128)


class AdminBackupModuleOut(BaseModel):
    id: str
    label: str
    description: str


class AdminBackupHistoryOut(BaseModel):
    id: int
    action: Literal["export", "import"]
    filename: str
    status: Literal["success", "failed"]
    detail: str | None = None
    createdAt: str


class StatementReconcileTxOut(BaseModel):
    id: str
    date: str
    description: str
    amount: float
    kind: Literal["expense", "income"]
    category: str | None = None


class StatementReconcileMatchOut(BaseModel):
    id: str
    amount: float
    system: StatementReconcileTxOut
    statement: StatementReconcileTxOut


class StatementReconcileOut(BaseModel):
    bank: str
    year: int
    month: int
    statementCount: int
    systemCount: int
    matches: list[StatementReconcileMatchOut]
    systemOnly: list[StatementReconcileTxOut]
    statementOnly: list[StatementReconcileTxOut]
