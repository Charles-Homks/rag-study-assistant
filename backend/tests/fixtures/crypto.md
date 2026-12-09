# Symmetric encryption

Symmetric encryption uses a single shared secret key for both encryption and decryption. The Advanced Encryption Standard (AES) is the most widely used symmetric cipher. AES-256 uses a 256-bit key and operates on 128-bit blocks. Symmetric ciphers are fast, which makes them suitable for encrypting large volumes of data. The main difficulty is key distribution: both parties must obtain the same secret key without an eavesdropper learning it.

# Asymmetric encryption

Asymmetric encryption, also called public-key cryptography, uses a key pair. The public key may be shared openly and is used to encrypt, while the private key is kept secret and is used to decrypt. RSA is a well-known asymmetric algorithm whose security rests on the difficulty of factoring the product of two large primes. Asymmetric operations are much slower than symmetric ones.

# Hybrid schemes

Hybrid schemes combine both approaches. A sender generates a random symmetric session key, encrypts the message with AES, and then encrypts the session key with the recipient's RSA public key. TLS uses this pattern so that the expensive public-key step happens only once per session. Course code CPT 515 covers these schemes in week six.
