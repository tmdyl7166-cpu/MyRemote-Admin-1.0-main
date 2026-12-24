import Foundation

enum UDAOwnerType: String, Codable {
    case personal = "personal"
    case company = "company"
}

struct RegisterRequest: Codable {
    let name: String
    let platform: String = "ios"
    let osVersion: String
    let agentVersion: String = "1.0.0"
    let ownerType: UDAOwnerType
    let publicKey: String
}

struct RegisterResponse: Codable {
    let deviceId: String
    let deviceKey: String
    let status: String
}

class DeviceRegistration {
    static let shared = DeviceRegistration()
    private let serverUrl: String
    private let enrollmentToken: String
    private let urlSession = URLSession.shared

    private init() {
        self.serverUrl = Bundle.main.object(forInfoDictionaryKey: "UDA_SERVER_URL") as? String ?? "http://127.0.0.1:8080"
        self.enrollmentToken = Bundle.main.object(forInfoDictionaryKey: "UDA_ENROLLMENT_TOKEN") as? String ?? ""
    }

    func register(request: RegisterRequest) async throws -> RegisterResponse {
        guard let url = URL(string: "\(serverUrl)/api/v1/devices/register") else {
            throw URLError(.badURL)
        }

        var urlRequest = URLRequest(url: url)
        urlRequest.httpMethod = "POST"
        urlRequest.setValue("application/json", forHTTPHeaderField: "Content-Type")
        urlRequest.setValue(enrollmentToken, forHTTPHeaderField: "X-Enrollment-Token")
        urlRequest.httpBody = try JSONEncoder().encode(request)

        let (data, response) = try await urlSession.data(for: urlRequest)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 201 else {
            throw URLError(.badServerResponse)
        }

        return try JSONDecoder().decode(RegisterResponse.self, from: data)
    }
}