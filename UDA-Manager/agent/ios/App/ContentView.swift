import SwiftUI

struct ContentView: View {
    @StateObject private var agent = UDAAgent.shared

    var body: some View {
        VStack(spacing: 20) {
            Text("UDA Agent")
                .font(.title)
                .fontWeight(.bold)

            Text("统一设备授权与远程管理")
                .font(.subheadline)
                .foregroundColor(.secondary)

            Divider()

            VStack(alignment: .leading, spacing: 12) {
                Text("授权状态")
                    .font(.headline)

                ForEach(agent.permissions) { permission in
                    HStack {
                        Text(permission.permission)
                        Spacer()
                        Text(permission.state.rawValue)
                            .foregroundColor(permission.state == .granted ? .green : .gray)
                    }
                }
            }
            .padding()

            Spacer()
        }
        .padding()
        .onAppear {
            agent.loadPermissions()
        }
    }
}

struct ContentView_Previews: PreviewProvider {
    static var previews: some View {
        ContentView()
    }
}