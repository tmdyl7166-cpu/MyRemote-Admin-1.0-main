import Foundation

class UDAAgent: ObservableObject {
    static let shared = UDAAgent()

    @Published var deviceId: String?
    @Published var deviceKey: String?
    @Published var permissions: [UDAPermission] = []
    @Published var isRegistered: Bool = false

    var deviceToken: String?

    private let registration = DeviceRegistration.shared
    private let authorization = AuthorizationManager.shared

    func initialize() {
        // 从本地持久化恢复设备身份
        if let savedId = UserDefaults.standard.string(forKey: "uda_device_id"),
           let savedKey = UserDefaults.standard.string(forKey: "uda_device_key") {
            self.deviceId = savedId
            self.deviceKey = savedKey
            self.isRegistered = true
        }
    }

    func register(name: String, osVersion: String, ownerType: UDAOwnerType, publicKey: String) async {
        let request = RegisterRequest(
            name: name,
            osVersion: osVersion,
            ownerType: ownerType,
            publicKey: publicKey
        )

        do {
            let response = try await registration.register(request: request)
            await MainActor.run {
                self.deviceId = response.deviceId
                self.deviceKey = response.deviceKey
                self.isRegistered = true
            }
            UserDefaults.standard.set(response.deviceId, forKey: "uda_device_id")
            UserDefaults.standard.set(response.deviceKey, forKey: "uda_device_key")
        } catch {
            print("Registration failed: \(error)")
        }
    }

    func loadPermissions() {
        // TODO: 从服务端获取权限列表
        self.permissions = []
    }
}