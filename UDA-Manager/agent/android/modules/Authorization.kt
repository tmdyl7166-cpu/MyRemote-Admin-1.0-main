package com.uda.agent.modules

import android.app.AlertDialog
import android.content.Context
import android.widget.Toast

class Authorization(private val context: Context) {

    enum class PermissionState {
        NOT_REQUESTED,
        PENDING_USER_APPROVAL,
        GRANTED,
        DENIED,
        REVOKED,
        EXPIRED
    }

    data class PermissionGrant(
        val permission: String,
        val state: PermissionState,
        val grantedAt: Long? = null,
        val expiresAt: Long? = null
    )

    private val grants = mutableMapOf<String, PermissionGrant>()

    fun requestPermission(permission: String, onResult: (Boolean) -> Unit) {
        val current = grants[permission]
        when (val state = current?.state) {
            PermissionState.GRANTED -> onResult(true)
            PermissionState.DENIED, PermissionState.REVOKED -> onResult(false)
            else -> {
                // Show user consent dialog
                AlertDialog.Builder(context)
                    .setTitle("授权请求")
                    .setMessage("应用请求 $permission 权限，是否允许？")
                    .setPositiveButton("同意") { _, _ ->
                        grants[permission] = PermissionGrant(permission, PermissionState.GRANTED, System.currentTimeMillis())
                        onResult(true)
                    }
                    .setNegativeButton("拒绝") { _, _ ->
                        grants[permission] = PermissionGrant(permission, PermissionState.DENIED)
                        onResult(false)
                    }
                    .setCancelable(false)
                    .show()
            }
        }
    }

    fun revokePermission(permission: String) {
        grants[permission] = PermissionGrant(permission, PermissionState.REVOKED)
        Toast.makeText(context, "已撤销 $permission 权限", Toast.LENGTH_SHORT).show()
    }

    fun checkPermission(permission: String): Boolean {
        return grants[permission]?.state == PermissionState.GRANTED
    }
}