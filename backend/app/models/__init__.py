"""SQLAlchemy ORM models for all PRAVAH database entities."""

from app.models.coordination import (
    AuditRecord,
    ChannelMembership,
    CommunicationChannel,
    Message,
    Notification,
)
from app.models.identity import Department, Profile, RescuePersonnel, RescueTeam, Role
from app.models.incident import (
    CivilianReport,
    Incident,
    IncidentClaim,
    IncidentClassification,
    IncidentReportAssociation,
    SupportingDepartmentAssignment,
)
from app.models.optimization import (
    AllocationAssignment,
    AllocationPlan,
    LocationUpdate,
    MissionUpdate,
    RescueMission,
    UrgencyAssessmentRecord,
    UrgencyConfiguration,
)
from app.models.resource import (
    ExternalResourceRequest,
    IncidentResourceRequirement,
    Resource,
    ResourceAvailabilityRecord,
    ResourceCapability,
    ResourceRequest,
)

__all__ = [
    "AllocationAssignment",
    "AllocationPlan",
    "AuditRecord",
    "ChannelMembership",
    "CivilianReport",
    "CommunicationChannel",
    "Department",
    "ExternalResourceRequest",
    "Incident",
    "IncidentClaim",
    "IncidentClassification",
    "IncidentReportAssociation",
    "IncidentResourceRequirement",
    "LocationUpdate",
    "Message",
    "MissionUpdate",
    "Notification",
    "Profile",
    "RescueMission",
    "RescuePersonnel",
    "RescueTeam",
    "Resource",
    "ResourceAvailabilityRecord",
    "ResourceCapability",
    "ResourceRequest",
    "Role",
    "SupportingDepartmentAssignment",
    "UrgencyAssessmentRecord",
    "UrgencyConfiguration",
]
