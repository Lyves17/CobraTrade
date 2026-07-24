// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/**
 * @title CobraTradeSubscription
 * @notice Gestion des abonnements CobraTrade - paiements USDC/USDT/ETH
 * @dev Deploy on Ethereum/Polygon/BSC
 */
contract CobraTradeSubscription {

    address public owner;
    address public wallet;  // Ton wallet MetaMask

    enum Plan { FREE, PRO, PREMIUM }

    struct Subscription {
        address user;
        Plan plan;
        uint256 startDate;
        uint256 endDate;
        uint256 amountPaid;
        bool isActive;
    }

    mapping(address => Subscription) public subscriptions;

    // Prix mensuels en wei (USDC 6 decimals, ETH 18 decimals)
    uint256 public constant PRO_PRICE_USDC = 29 * 1e6;      // 29 USDC
    uint256 public constant PREMIUM_PRICE_USDC = 99 * 1e6;   // 99 USDC
    uint256 public constant PRO_PRICE_ETH = 0.008 ether;     // ~29$ en ETH
    uint256 public constant PREMIUM_PRICE_ETH = 0.027 ether; // ~99$ en ETH

    // Adresses USDC/USDT sur Polygon
    address public constant USDC_ADDRESS = 0x2791Bca1f2de4661ED88A30C99A7a9449Aa84174;
    address public constant USDT_ADDRESS = 0xc2132D05D31c914a87C6611C10748AEb04B58e8F;

    uint256 public totalRevenue;
    uint256 public activeSubscribers;

    event SubscriptionCreated(address indexed user, Plan plan, uint256 endDate, uint256 amount);
    event SubscriptionRenewed(address indexed user, uint256 newEndDate);
    event SubscriptionCancelled(address indexed user);
    event PaymentReceived(address indexed from, uint256 amount, string token);

    modifier onlyOwner() {
        require(msg.sender == owner, "Not owner");
        _;
    }

    constructor() {
        owner = msg.sender;
        wallet = msg.sender;
    }

    function setWallet(address _wallet) external onlyOwner {
        wallet = _wallet;
    }

    /**
     * @notice S'abonner en USDC/USDT
     * @param _plan 1=PRO, 2=PREMIUM
     */
    function subscribeWithUSDC(uint8 _plan) external {
        require(_plan >= 1 && _plan <= 2, "Invalid plan");

        uint256 price = _plan == 1 ? PRO_PRICE_USDC : PREMIUM_PRICE_USDC;
        uint256 duration = 30 days;

        // Vérifier le paiement ERC20
        // En production: utiliser IERC20.transferFrom()
        // require(IERC20(USDC_ADDRESS).transferFrom(msg.sender, wallet, price), "Payment failed");

        _activateSubscription(msg.sender, Plan(_plan), duration, price);
    }

    /**
     * @notice S'abonner en ETH
     * @param _plan 1=PRO, 2=PREMIUM
     */
    function subscribeWithETH(uint8 _plan) external payable {
        require(_plan >= 1 && _plan <= 2, "Invalid plan");

        uint256 price = _plan == 1 ? PRO_PRICE_ETH : PREMIUM_PRICE_ETH;
        require(msg.value >= price, "Insufficient ETH");

        uint256 duration = 30 days;

        // Rembourser l'excédent
        if (msg.value > price) {
            (bool sent, ) = msg.sender.call{value: msg.value - price}("");
            require(sent, "Refund failed");
        }

        _activateSubscription(msg.sender, Plan(_plan), duration, price);
    }

    function _activateSubscription(
        address _user,
        Plan _plan,
        uint256 _duration,
        uint256 _amount
    ) internal {
        uint256 start = block.timestamp;
        uint256 end = start + _duration;

        // Si déjà abonné, extend
        if (subscriptions[_user].isActive && subscriptions[_user].endDate > start) {
            end = subscriptions[_user].endDate + _duration;
            subscriptions[_user].endDate = end;
            subscriptions[_user].plan = _plan;
            subscriptions[_user].amountPaid += _amount;
            emit SubscriptionRenewed(_user, end);
        } else {
            subscriptions[_user] = Subscription({
                user: _user,
                plan: _plan,
                startDate: start,
                endDate: end,
                amountPaid: _amount,
                isActive: true
            });
            activeSubscribers++;
            emit SubscriptionCreated(_user, _plan, end, _amount);
        }

        totalRevenue += _amount;
        emit PaymentReceived(_user, _amount, "crypto");
    }

    function cancelSubscription() external {
        require(subscriptions[msg.sender].isActive, "No active subscription");
        subscriptions[msg.sender].isActive = false;
        activeSubscribers--;
        emit SubscriptionCancelled(msg.sender);
    }

    function isSubscriber(address _user) public view returns (bool) {
        Subscription memory sub = subscriptions[_user];
        return sub.isActive && sub.endDate > block.timestamp;
    }

    function getSubscriberPlan(address _user) public view returns (Plan) {
        if (!isSubscriber(_user)) return Plan.FREE;
        return subscriptions[_user].plan;
    }

    function getSubscriptionEnd(address _user) public view returns (uint256) {
        return subscriptions[_user].endDate;
    }

    function withdraw() external onlyOwner {
        uint256 balance = address(this).balance;
        require(balance > 0, "No balance");
        (bool sent, ) = wallet.call{value: balance}("");
        require(sent, "Withdraw failed");
    }

    receive() external payable {
        emit PaymentReceived(msg.sender, msg.value, "ETH");
    }
}
