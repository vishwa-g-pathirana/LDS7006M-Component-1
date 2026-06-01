// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;


contract PatientRecordContract {

    // State variables

    /// @notice Running total of records ever added (never decremented).
    uint256 public totalRecords;

    /// @notice Address of the account that deployed the contract.
    address public owner;

    // Data structures

    /**
     * @dev  Encapsulates a single patient record.
     *       `exists` guards against default-zero reads on missing mappings.
     */
    struct PatientRecord {
        uint256 recordId;
        string  patientName;
        string  diagnosis;
        string  treatment;
        address providerAddress;   // current authorised holder
        uint256 timestamp;         // block.timestamp at creation / transfer
        bool    exists;
    }

    // Storage mappings

    /// @dev  recordId => PatientRecord
    mapping(uint256 => PatientRecord) private records;

    /// @dev  provider address => authorised flag
    mapping(address => bool) private authorisedProviders;

    // Events – emitted for every state change (audit trail)

    event ProviderAuthorised(address indexed provider, bool status);
    event RecordAdded(
        uint256 indexed recordId,
        string  patientName,
        address indexed provider,
        uint256 timestamp
    );
    event RecordTransferred(
        uint256 indexed recordId,
        address indexed fromProvider,
        address indexed toProvider,
        uint256 timestamp
    );

    // Modifiers

    /// @dev  Restricts a function to the contract owner.
    modifier onlyOwner() {
        require(msg.sender == owner, "PatientRecordContract: caller is not the owner");
        _;
    }

    /// @dev  Restricts a function to authorised healthcare providers.
    modifier onlyAuthorised() {
        require(
            authorisedProviders[msg.sender],
            "PatientRecordContract: caller is not an authorised provider"
        );
        _;
    }

    /// @dev  Ensures a record with the given ID already exists.
    modifier recordExists(uint256 recordId) {
        require(records[recordId].exists, "PatientRecordContract: record does not exist");
        _;
    }

    // Constructor

    /**
     * @notice Deploy the contract.  The deployer becomes the owner and is
     *         automatically added as an authorised provider.
     */
    constructor() {
        owner = msg.sender;
        authorisedProviders[msg.sender] = true;
        emit ProviderAuthorised(msg.sender, true);
    }

    // Owner administration

    /**
     * @notice Grant or revoke authorisation for a healthcare provider.
     * @param  provider  Ethereum address of the provider.
     * @param  status    true = authorise, false = revoke.
     */
    function setProviderAuthorisation(address provider, bool status)
        external
        onlyOwner
    {
        require(provider != address(0), "PatientRecordContract: zero address");
        authorisedProviders[provider] = status;
        emit ProviderAuthorised(provider, status);
    }

    // Core functions

    /**
     * @notice Add a new patient record to the blockchain.
     *         Only authorised providers may call this function.
     *
     * @param  patientName  Full name of the patient.
     * @param  diagnosis    Clinical diagnosis.
     * @param  treatment    Prescribed treatment.
     *
     * @return recordId     The unique ID assigned to the new record.
     */
    function addRecord(
        string calldata patientName,
        string calldata diagnosis,
        string calldata treatment
    )
        external
        onlyAuthorised
        returns (uint256 recordId)
    {
        require(bytes(patientName).length > 0, "PatientRecordContract: empty patient name");
        require(bytes(diagnosis).length  > 0, "PatientRecordContract: empty diagnosis");
        require(bytes(treatment).length  > 0, "PatientRecordContract: empty treatment");

        // totalRecords starts at 0; first record gets ID 1.
        totalRecords += 1;
        recordId = totalRecords;

        records[recordId] = PatientRecord({
            recordId:        recordId,
            patientName:     patientName,
            diagnosis:       diagnosis,
            treatment:       treatment,
            providerAddress: msg.sender,
            timestamp:       block.timestamp,
            exists:          true
        });

        emit RecordAdded(recordId, patientName, msg.sender, block.timestamp);
    }

    /**
     * @notice Transfer a patient record to another authorised provider.
     *         Only the current record holder may initiate a transfer.
     *
     * @param  recordId     ID of the record to transfer.
     * @param  newProvider  Ethereum address of the receiving provider.
     */
    function transferRecord(uint256 recordId, address newProvider)
        external
        onlyAuthorised
        recordExists(recordId)
    {
        PatientRecord storage rec = records[recordId];

        require(
            rec.providerAddress == msg.sender,
            "PatientRecordContract: only the current provider can transfer this record"
        );
        require(
            authorisedProviders[newProvider],
            "PatientRecordContract: recipient is not an authorised provider"
        );
        require(newProvider != msg.sender, "PatientRecordContract: cannot transfer to self");

        address previous = rec.providerAddress;
        rec.providerAddress = newProvider;
        rec.timestamp       = block.timestamp;

        emit RecordTransferred(recordId, previous, newProvider, block.timestamp);
    }

    // View / read functions (no gas cost when called off-chain)

    /**
     * @notice Retrieve all fields of a patient record.
     * @param  recordId  The record to look up.
     */
    function getRecord(uint256 recordId)
        external
        view
        recordExists(recordId)
        returns (
            uint256 id,
            string  memory patientName,
            string  memory diagnosis,
            string  memory treatment,
            address providerAddress,
            uint256 timestamp
        )
    {
        PatientRecord storage rec = records[recordId];
        return (
            rec.recordId,
            rec.patientName,
            rec.diagnosis,
            rec.treatment,
            rec.providerAddress,
            rec.timestamp
        );
    }

    /**
     * @notice Check whether an address is an authorised provider.
     * @param  provider  Address to query.
     */
    function isAuthorisedProvider(address provider)
        external
        view
        returns (bool)
    {
        return authorisedProviders[provider];
    }

    /**
     * @notice Check whether a record with the given ID exists.
     */
    function recordExistsCheck(uint256 recordId)
        external
        view
        returns (bool)
    {
        return records[recordId].exists;
    }
}
