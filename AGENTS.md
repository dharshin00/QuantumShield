# QuantumShield repository guidance

Keep the application in this directory. Preserve the server-managed trust model and document any cryptographic or protocol change. Use established primitives and verify compatibility with the current suite before changing envelope encodings.

Run the Python tests from this directory and the npm tests and build from frontend/. Review migration changes with both supported database dialects. Use disposable databases for integration testing. Never commit environment secrets, key material, local databases or build output.
