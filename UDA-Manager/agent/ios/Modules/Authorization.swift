import Foundation

enum UDAPermissionState: String, Codable, CaseIterable {
    case notRequested = "NOT_REQUESTED"
    case pendingUserApproval = "PENDING_USER_APPROVAL"
    case granted = "GRANTED"
    case denied = "DENIED"
    case revoked = "REVOKED"
    case expired = "EXPIRED"
}

struct UDAPermission: Identifiable, Codable {
    let id = UUID()
    let permission: String
    let state: UDAPermissionState
    let grantedAt: Date?
    let expiresAt: Date?
}

class AuthorizationManager {
    static let shared = AuthorizationManager()
    private var grants: [String: UDAPermissionState] = [:]
    private let queue = DispatchQueue(label: "com.uda.agent.authorization", attributes: .concurrent)

    func checkPermission(_ permission: String) -> Bool {
        var result = false
        queue.sync {
            result = grants[permission] == .granted
        }
        return result
    }

    func requestPermission(_ permission: String, completion: @escaping (Bool) -> Void) {
        queue.async(flags: .barrier) {
            if let state = self.grants[permission] {
                switch state {
                case .granted:
                    DispatchQueue.main.async { completion(true) }
                case .denied, .revoked:
                    DispatchQueue.main.async { completion(false) }
                default:
                    break
                }
                return
            }
            // In production, show native iOS permission dialog
            self.grants[permission] = .pendingUserApproval
            DispatchQueue.main.async {
                // Present system permission UI here
                completion(false) // Wait for user action
            }
        }
    }

    func revokePermission(_ permission: String) {
        queue.async(flags: .barrier) {
            self.grants[permission] = .revoked
        }
    }
}