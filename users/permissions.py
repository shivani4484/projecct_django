"""
Custom permission classes for role-based access control.
"""

from rest_framework import permissions


class IsAdminUser(permissions.BasePermission):
    """
    Permission class to allow access only to admin users.
    """
    
    def has_permission(self, request, view):
        """Check if user is authenticated and has admin role."""
        return (
            request.user and
            request.user.is_authenticated and
            request.user.is_admin
        )


class IsExaminerUser(permissions.BasePermission):
    """
    Permission class to allow access only to examiner users.
    """
    
    def has_permission(self, request, view):
        """Check if user is authenticated and has examiner role."""
        return (
            request.user and
            request.user.is_authenticated and
            request.user.is_examiner
        )


class IsCandidateUser(permissions.BasePermission):
    """
    Permission class to allow access only to candidate users.
    """
    
    def has_permission(self, request, view):
        """Check if user is authenticated and has candidate role."""
        return (
            request.user and
            request.user.is_authenticated and
            request.user.is_candidate
        )


class IsAdminOrExaminer(permissions.BasePermission):
    """
    Permission class to allow access to admin or examiner users.
    """
    
    def has_permission(self, request, view):
        """Check if user is authenticated and has admin or examiner role."""
        return (
            request.user and
            request.user.is_authenticated and
            (request.user.is_admin or request.user.is_examiner)
        )


class IsOwnerOrAdmin(permissions.BasePermission):
    """
    Permission class to allow access to object owner or admin users.
    """
    
    def has_object_permission(self, request, view, obj):
        """Check if user is the owner of the object or an admin."""
        # Admin users can access any object
        if request.user.is_admin:
            return True
        
        # Check if object has a user field and user is the owner
        if hasattr(obj, 'user'):
            return obj.user == request.user
        
        # Check if object has a candidate field and user is the candidate
        if hasattr(obj, 'candidate'):
            return obj.candidate == request.user
        
        # Check if object has a created_by field and user is the creator
        if hasattr(obj, 'created_by'):
            return obj.created_by == request.user
        
        # If object is the user itself
        if obj == request.user:
            return True
        
        return False


class IsVerifiedUser(permissions.BasePermission):
    """
    Permission class to allow access only to verified users.
    """
    
    def has_permission(self, request, view):
        """Check if user is authenticated and verified."""
        return (
            request.user and
            request.user.is_authenticated and
            request.user.is_verified
        )


class CanManageExams(permissions.BasePermission):
    """
    Permission class for exam management operations.
    """
    
    def has_permission(self, request, view):
        """Check if user can manage exams (admin or examiner)."""
        return (
            request.user and
            request.user.is_authenticated and
            request.user.is_verified and
            (request.user.is_admin or request.user.is_examiner)
        )


class CanTakeExams(permissions.BasePermission):
    """
    Permission class for taking exams.
    """
    
    def has_permission(self, request, view):
        """Check if user can take exams (verified candidate)."""
        return (
            request.user and
            request.user.is_authenticated and
            request.user.is_verified and
            request.user.is_candidate
        )


class CanViewProctoring(permissions.BasePermission):
    """
    Permission class for viewing proctoring data.
    """
    
    def has_permission(self, request, view):
        """Check if user can view proctoring data (admin or examiner)."""
        return (
            request.user and
            request.user.is_authenticated and
            (request.user.is_admin or request.user.is_examiner)
        )


class CanEvaluateExams(permissions.BasePermission):
    """
    Permission class for exam evaluation operations.
    """
    
    def has_permission(self, request, view):
        """Check if user can evaluate exams (admin or examiner)."""
        return (
            request.user and
            request.user.is_authenticated and
            request.user.is_verified and
            (request.user.is_admin or request.user.is_examiner)
        )