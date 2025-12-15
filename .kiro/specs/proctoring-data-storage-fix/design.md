# Design Document

## Overview

This design document outlines the comprehensive solution for fixing the proctoring system's data storage and examiner access functionality. The solution includes enhanced database models, improved file storage organization, comprehensive examiner dashboards, and robust data export capabilities.

## Architecture

### High-Level Architecture

```mermaid
graph TB
    A[Exam Session] --> B[Proctoring Session]
    B --> C[Recording Manager]
    B --> D[Incident Detector]
    B --> E[Monitoring Services]
    
    C --> F[Video Storage]
    C --> G[Audio Storage]
    C --> H[Screenshot Storage]
    
    D --> I[Incident Database]
    E --> J[Activity Logs]
    
    K[Examiner Dashboard] --> L[Session Viewer]
    K --> M[Data Exporter]
    K --> N[Real-time Monitor]
    
    L --> B
    L --> I
    L --> F
    L --> G
    L --> H
```

### Storage Architecture

```mermaid
graph LR
    A[Media Files] --> B[Organized Directory Structure]
    B --> C[/recordings/YYYY/MM/DD/session_id/]
    C --> D[video.webm]
    C --> E[audio.webm]
    C --> F[screenshots/]
    F --> G[incident_*.png]
    
    H[Database] --> I[ProctoringSession]
    H --> J[ProctoringRecording]
    H --> K[ProctoringIncident]
    
    I --> L[file_paths]
    J --> L
    K --> M[screenshot_paths]
```

## Components and Interfaces

### 1. Enhanced Database Models

#### ProctoringRecording Model
- Stores metadata for all recording files (video, audio, screenshots)
- Links recordings to sessions and incidents
- Tracks file paths, sizes, durations, and checksums
- Supports multiple recording types per session

#### Enhanced ProctoringSession Model
- Improved metadata storage for browser and system information
- Better tracking of recording paths and statistics
- Enhanced status management and duration calculations

#### Enhanced ProctoringIncident Model
- Comprehensive incident categorization and severity tracking
- Screenshot and video timestamp linking
- Metadata storage for contextual information
- Review and false positive marking capabilities

### 2. File Storage Manager

#### Recording Storage Service
- Organized directory structure: `/recordings/YYYY/MM/DD/session_id/`
- Automatic file naming and path generation
- File integrity verification and corruption detection
- Storage quota management and cleanup policies

#### Media Processing Pipeline
- Video chunk processing and concatenation
- Audio processing and anomaly detection
- Screenshot capture and optimization
- Format conversion and compression

### 3. Examiner Dashboard System

#### Dashboard Views
- **Main Dashboard**: Overview of all proctoring sessions with filtering
- **Session Detail**: Comprehensive view of individual sessions
- **Real-time Monitor**: Live monitoring of active sessions
- **Analytics Dashboard**: Statistics and reporting

#### Data Visualization
- Timeline view of incidents and recordings
- Interactive charts for incident patterns
- Session statistics and health indicators
- Export and download interfaces

### 4. Data Export System

#### Export Formats
- JSON export with complete session data
- CSV export for incident analysis
- Media file packaging for offline review
- Audit trail generation

#### Security and Access Control
- Role-based access to recordings and data
- Audit logging for all access attempts
- Secure download tokens and expiration
- Data privacy compliance features

## Data Models

### ProctoringRecording Model

```python
class ProctoringRecording(models.Model):
    RECORDING_TYPES = [
        ('video', 'Video Recording'),
        ('audio', 'Audio Recording'),
        ('screenshot', 'Screenshot'),
        ('screen_capture', 'Screen Capture'),
    ]
    
    session = models.ForeignKey(ProctoringSession, related_name='recordings')
    recording_type = models.CharField(max_length=20, choices=RECORDING_TYPES)
    file_path = models.CharField(max_length=500)
    file_size = models.BigIntegerField()
    duration = models.PositiveIntegerField()  # seconds
    timestamp = models.DateTimeField()
    checksum = models.CharField(max_length=64)  # SHA-256
    metadata = models.JSONField(default=dict)
```

### Enhanced ProctoringSession Model

```python
class ProctoringSession(models.Model):
    # ... existing fields ...
    
    # Enhanced metadata storage
    start_time = models.DateTimeField()
    end_time = models.DateTimeField(null=True, blank=True)
    browser_info = models.JSONField(default=dict)
    system_info = models.JSONField(default=dict)
    
    # Recording statistics
    total_recording_size = models.BigIntegerField(default=0)
    video_duration = models.PositiveIntegerField(default=0)
    audio_duration = models.PositiveIntegerField(default=0)
    screenshot_count = models.PositiveIntegerField(default=0)
```

### Enhanced ProctoringIncident Model

```python
class ProctoringIncident(models.Model):
    # ... existing fields ...
    
    # Enhanced categorization
    session = models.ForeignKey(ProctoringSession, related_name='incidents')
    incident_type = models.CharField(max_length=50, choices=INCIDENT_TYPES)
    severity = models.CharField(max_length=20, choices=SEVERITY_LEVELS)
    description = models.TextField()
    metadata = models.JSONField(default=dict)
    
    # Evidence linking
    screenshot_path = models.CharField(max_length=500, blank=True)
    video_timestamp = models.PositiveIntegerField(null=True, blank=True)
    recording = models.ForeignKey(ProctoringRecording, null=True, blank=True)
```

## Error Handling

### File Storage Errors
- Disk space monitoring and alerts
- Automatic fallback to alternative storage locations
- Graceful degradation when storage is unavailable
- Recovery mechanisms for interrupted recordings

### Recording Failures
- Automatic retry mechanisms for failed recordings
- Alternative recording methods (canvas capture, etc.)
- User notification of recording issues
- Incident logging for technical failures

### Access Control Errors
- Proper permission validation for all operations
- Secure error messages that don't leak information
- Audit logging for unauthorized access attempts
- Rate limiting for download requests

## Testing Strategy

### Unit Tests
- Model validation and business logic
- File storage operations and path generation
- Data export functionality
- Permission and access control

### Integration Tests
- End-to-end recording and storage workflow
- Dashboard functionality and data retrieval
- Real-time monitoring and notifications
- Cross-browser compatibility for recording

### Performance Tests
- Large file upload and download performance
- Database query optimization for large datasets
- Storage I/O performance under load
- Memory usage during video processing

### Security Tests
- Access control validation
- File path traversal prevention
- Data export authorization
- Recording file security

## Implementation Phases

### Phase 1: Database and Storage Foundation
1. Update database models with new fields and relationships
2. Implement file storage organization and management
3. Create recording metadata tracking system
4. Add basic file integrity verification

### Phase 2: Enhanced Recording System
1. Improve video/audio recording quality and reliability
2. Implement screenshot capture for incidents
3. Add recording chunk processing and concatenation
4. Create storage cleanup and retention policies

### Phase 3: Examiner Dashboard
1. Build comprehensive dashboard interface
2. Implement session detail views with timeline
3. Add filtering and search capabilities
4. Create real-time monitoring features

### Phase 4: Data Export and Analytics
1. Implement comprehensive data export functionality
2. Add analytics and reporting features
3. Create audit trail and access logging
4. Optimize performance for large datasets

### Phase 5: Advanced Features
1. Add streaming capabilities for large recordings
2. Implement advanced incident pattern detection
3. Create automated reporting and alerts
4. Add integration with external analysis tools